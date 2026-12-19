# Lane 4 slice C: the conversation stage, the clean view's centerpiece. Enter (or a click on someone) opens a page of
# warm paper at the right of the screen on the one you talk with: their face (its look from art.gd, its expression
# from what stands between you), their name, role and what they were last seen doing; the promises between the
# two of you (promise_list.gd's own lines); everything your body witnessed pass between you, as a scrolling thread;
# "<Name> is thinking…" while your line or your offer waits on them; and chips for what the server offers you to do
# with them now (yes or no to their ask, hand a thing, give, make good, a deal), each sent through the controller's
# own _choose, so a give still asks for its second press (C3). The chat line moves into the stage's foot while it
# is open (the same LineEdit: a line typed there goes where Enter's always goes, game_rules.aim).
# Lane 9 slice C: over the chat line, two or three quiet starters, a line to begin with (about their ask, what one
# of you owes, a broken word, a trade, or just how their day goes); a click or 1 to 3 (the line empty, no E list
# open) says it to them at once, through the controller's own say (say_to_target).
# Wave E C-E1 (Aorangi Wave D 02 §2.2): a say-back (their ask that reads your line back to you, "Do you mean you'll
# bring me 2 food by noon tomorrow?") words its chips "Yes, that's it" and "No, not that" under a muted
# Asked: “<their question>” (still agree and decline, through the same pending path), and the prompt closes as its
# entry leaves view.asks (C7: no close event names you). A line of yours that held nothing is tagged in the thread
# "not taken as a promise", with why in words: your own `unheld {to, why, line}` (sent since Engine 156), or, with G2,
# their reply marked `held` "unheld"; one tag a turn, and never on a line without one of the two.
# C-E1b: the thread's last THREAD_MAX rows are lines that show (an unheld, which only tags, takes none of them); a new
# welcome's reset narrows the verbs column the question widened; the reasons are inhabit_ui.gd's (the feed says them too).
# What is shown came to this body: the view, the events and the words the server sent it.
extends PanelContainer

const Art := preload("res://scripts/art.gd")
const Look := preload("res://scripts/game_look.gd")
const Words := preload("res://scripts/inhabit_ui.gd")
const Promises := preload("res://scripts/promise_list.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const StoryThread := preload("res://scripts/story_thread.gd")
const LedgerCue := preload("res://scripts/ledger_cue.gd")

const TALK_KINDS := ["said", "reply", "voiced", "ask", "offered", "deal", "contract", "kept", "breach", "missed", "mended",
		"unheld"]  # unheld: never a line of its own; it tags the line it names (unheld_cues)
const STRIP_MAX := 3          # promise lines on the stage; the rest are in the journal
const GONE_S := 2.0           # they are out of earshot this long: the stage closes
const HAPPY_TICKS := 18       # a word kept or a gift within three hours of village time: they look happy
const THREAD_MAX := 80        # thread lines kept
const LANDMARKS := ["plaza", "market", "workshop", "field", "woods"]
const GIVE_ACTS := ["give_food", "give_coin", "hand"]
const FACE := 92.0
const DOCK_MARGIN_MIN := 16.0
const DOCK_MARGIN_MAX := 124.0
const DOCK_BOTTOM := 26.0
const DOCK_H_MIN := 204.0
const DOCK_H_MAX := 240.0
const PORTRAIT_LIFT := 40.0    # 3B portrait popup: portrait rises cleanly above the top rail of the bottom dock
const NARROW := 760.0          # a screen narrower than this: kept for width_for() compatibility
const ECHO_TICKS := 3          # your own line shows early for at most this many ticks while its tick is on the way
const FULL_S := 0.5            # with nothing seen to change, the stage still looks again this often
const STARTERS_MAX := 3        # starter lines over the chat line, and the keys 1 to 3 that say them
const SAYBACK := "sayback"     # C-E1: the ask that reads your own line back to you (G1 sends it; Engine 156 never does)
const SAYBACK_YES := "Yes, that's it"
const SAYBACK_NO := "No, not that"
const ASKED_LINES := 2         # the say-back's question over its chips: at most this many lines
const ASKED_FS := Look.FS_SMALL - 1
const ASKED_MAX := 64          # ...or this many characters, where no width is known
const ASKED_PAD := 14.0        # room the verbs column keeps beside it (its scroll bar)
const ASKED_COL := 250.0       # the verbs column's widest while the question shows (two rows of 152 hold "Do you mean you'll…")
const ASKED_SHARE := 0.25      # ...as a share of the dock's width, so a small screen keeps its thread
const UNHELD_TAG := "not taken as a promise"    # your line that held nothing, tagged in the thread
const UNHELD_REPLY_TAG := "nothing was agreed"  # G2: their reply marked `held` "unheld", where no line of yours is tagged
# Why a line held nothing, by its `unheld` event's `why` (every key of sim_twoway.UNHELD_SAY and "released"): the
# feed's words too, so they are kept in inhabit_ui.gd (C-E1b) and named here as the stage has always named them.
const UNHELD_WHY := Words.UNHELD_WHY
const UNHELD_ELSE := Words.UNHELD_ELSE  # a reason this client doesn't know yet

var ctl = null                 # ctl_inhabitant
var target_id := -1
var expr := "neutral"
var heard := []                # [tick, who, to, text]: words heard near you, kept for the thread (to: id or -1)
var _face: Control
var _face_anchor: Control
var _cols: HBoxContainer
var _left: VBoxContainer
var _right: VBoxContainer
var _name: Label
var _role: Label
var _doing: Label
var _strip: RichTextLabel
var _strip_box: PanelContainer
var _thread: RichTextLabel
var _thinking: Label
var _deal_head: Label
var _deal_scroll: ScrollContainer
var _deal_chips: HFlowContainer
var _chips: VBoxContainer
var _starter_row: HFlowContainer
var starter_provider: Callable # optional: (target_id, them_name, sub, asks, offer, view, me_id) -> [{label, text}]
var starters := []             # the starters shown now, [{label, text}] (empty while the row is hidden)
var _slot: Control
var _hint: Label
var _saved := {}               # the chat's anchors, offsets and row style, put back as the stage closes
var _saved_row_sb: StyleBox = null
var _gone_at := -1.0
var _thread_key := ""
var _chip_key := ""
var _strip_key := ""
var _was_thinking := false
var _their_n := -1           # their words to you in the thread, as last counted (-1: not yet, since it opened)
var sent := []                # [tick, to, text]: your lines on their way, shown at once (note_sent) until their event comes
var _sent_ver := 0
var _sig := []                # what _refresh last ran on (_signature): a frame where none of it changed does nothing
var _sig_view = null
var _sig_at := -1.0
var _face_key := ""
var _had_e := false
var _asked_wide := false      # C-E1: the verbs column is widened for a say-back's question over its chips


# ---------------------------------------------------------------- what the stage shows (pure, tests/test_convo.gd)

static func sub_book(promises: Dictionary, them: int) -> Dictionary:
	## The contracts in your book that have a clause by `them` or to `them`: the promises between the two of you.
	var out := {}
	for cid in promises:
		for c in promises[cid]:
			if typeof(c) == TYPE_DICTIONARY and (int(c.get("by", -1)) == them or int(c.get("to", -1)) == them):
				out[cid] = promises[cid]
				break
	return out


static func involves(e: Dictionary, id: int) -> bool:
	## Whether event `e` is by `id` or names them: with, to, from, target, or among a contract's parties.
	if e.get("actor") != null and int(e["actor"]) == id:
		return true
	var d: Dictionary = e.get("data", {})
	for k in ["with", "to", "from", "target"]:
		if typeof(d.get(k)) in [TYPE_INT, TYPE_FLOAT] and int(d[k]) == id:
			return true
	var parties = d.get("parties", [])
	return parties is Array and parties.any(func(p): return int(p) == id)


static func filter_events(events: Array, me: int, them: int) -> Array:
	## What passed between you and `them`, of what your body witnessed: words, asks, offers, deals and promises.
	return events.filter(func(e): return str(e.get("kind", "")) in TALK_KINDS and involves(e, me) and involves(e, them))


static func goods_events(events: Array, me: int, them: int) -> Array:
	## economy-1: your buys that name `them`, and those that found them with none to sell (receipts, which
	## filter_events leaves to the feed).
	var out := []
	for e in events:
		if str(e.get("kind", "")) == "receipt" and e.get("actor") != null and int(e["actor"]) == me and involves(e, them) \
				and (GoodsTable.is_none_to_sell(e) or not GoodsTable.goods_of(e).is_empty()):
			out.append(e)
	return out


static func ledger_receipts(events: Array, me: int, them: int) -> Array:
	## P2: completed give, hand, ask-answer and settle receipts involving `me` and `them` (including Engine 98
	## typed-act receipts), skipping `started`/non-terminal receipts and skipping a `settle` receipt on a tick
	## that already has a `kept` or `mended` event with `them`.
	var settled_ticks := {}
	for e in events:
		if str(e.get("kind", "")) in ["kept", "mended"] and involves(e, me) and involves(e, them):
			settled_ticks[int(e.get("tick", -1))] = true
	var out := []
	for e in events:
		if str(e.get("kind", "")) != "receipt" or not (involves(e, me) and involves(e, them)):
			continue
		var d: Dictionary = e.get("data", {}) if e.get("data") is Dictionary else {}
		var act := str(d.get("action", ""))
		if not (act in LedgerCue.LEDGER_RECEIPTS):
			continue
		if act == "settle" and settled_ticks.has(int(e.get("tick", -1))):
			continue
		if LedgerCue.convo_receipt_line(e, me, {}) == "":
			continue
		out.append(e)
	return out


static func _failed_agrees(events: Array, me: int, them: int) -> Dictionary:
	## Failed ask-settlement receipts by `them` on the same tick / citing our `agree` receipt.
	var out := {}
	for e in events:
		if str(e.get("kind", "")) != "receipt":
			continue
		var d = e.get("data", {})
		if d is Dictionary and not d.get("ok", false) and str(d.get("action", "")) in LedgerCue.ASK_SETTLE_ACTS \
				and e.get("actor") != null and int(e["actor"]) == them:
			var why := str(d.get("why", ""))
			if why == "":
				continue
			var parents = e.get("parents", [])
			if parents is Array:
				for pid in parents:
					out["id:%d" % int(pid)] = why
			if typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] and int(d["to"]) == me:
				out["tick:%d" % int(e.get("tick", -1))] = why
	return out


static func thread_line(e: Dictionary, me: Dictionary, names: Dictionary, kinds := {}, cues := {}) -> String:
	## One event as a line of the thread, in ink for paper: words said as the speaker and their words, the rest
	## as the feed says it (inhabit_ui.describe), quieter. "" for nothing to show. `cues` (unheld_cues): a line's
	## tag by its event id, said after its words, muted.
	var d: Dictionary = e.get("data", {})
	var kind := str(e.get("kind", ""))
	if kind == "unheld":
		return ""  # never a line of its own: the line it names carries its tag
	var me_id := int(me.get("id", -1))
	var words := ""
	if kind == "said":
		words = str(d.get("text", ""))
	elif kind in ["reply", "voiced"]:
		words = str(d.get("says", ""))
	if words != "":
		var mine: bool = e.get("actor") != null and int(e["actor"]) == me_id
		var who := "You" if mine else str(names.get(int(e["actor"]) if e.get("actor") != null else -1, "Someone"))
		var out := "[color=#%s][b]%s[/b][/color]  \u201c%s\u201d" % [(Look.DOCK_BRACKET if mine else Look.DOCK_TEXT).to_html(false),
				who.replace("[", "[lb]"), words.replace("[", "[lb]")]
		var tag := str(cues.get(int(e["id"]), "")) if typeof(e.get("id")) in [TYPE_INT, TYPE_FLOAT] else ""
		if tag != "":
			out += "  [color=#%s][i]\u00b7 %s[/i][/color]" % [Look.DOCK_MUTED.to_html(false), tag.replace("[", "[lb]")]
		return out
	var line := Words.describe(e, me, names, kinds).strip_edges()
	if line == "":
		return ""
	var tags := RegEx.create_from_string("\\[/?(color|i|b)[^\\]]*\\]")
	return "[color=#%s][i]%s[/i][/color]" % [Look.DOCK_MUTED.to_html(false), tags.sub(line, "", true).replace("\n    ", " ")]


static func unheld_reason(why: String) -> String:
	## Why a line of yours held nothing, in a few words, by its `unheld` event's `why` (UNHELD_WHY; UNHELD_ELSE for a
	## reason this client doesn't know): inhabit_ui.unheld_reason's, the feed's words.
	return Words.unheld_reason(why)


static func unheld_tag(why: String) -> String:
	## The tag on a line of yours that held nothing: "not taken as a promise: they couldn't settle anything new just then".
	return "%s: %s" % [UNHELD_TAG, unheld_reason(why)]


static func _id_of(v) -> int:
	return int(v) if typeof(v) in [TYPE_INT, TYPE_FLOAT] else -1


static func unheld_cues(events: Array, me: int, them: int) -> Dictionary:
	## The lines between you and `them` tagged as not taken as a promise, {event id: tag}, one a turn (a turn is your
	## said line, by the event id the engine names as its `line`). Your own `unheld {to, why, line}` tags the said line
	## it names, with why (Engine 156 sends it). With G2 their reply may carry `held` "unheld": the turn it answers is
	## the one your latest unheld to them named, else your latest line to them; it is tagged only where that turn has
	## no tag yet (the line's own unheld not in sight), and then the reply, as the said line has no unheld of its own.
	## Nothing else is ever tagged: not a line with neither, nor another's unheld, nor a reply to someone else.
	var out := {}
	var turns := {}           # the turns already tagged, by their line
	var last_line := -1       # your latest line to them so far
	var last_unheld := -1     # the line your latest unheld to them named
	for e in events:
		if not (e is Dictionary) or not (e.get("data") is Dictionary):
			continue
		var d: Dictionary = e["data"]
		var kind := str(e.get("kind", ""))
		var actor := _id_of(e.get("actor"))
		if kind == "said" and actor == me and me >= 0 and _id_of(d.get("with")) == them:
			last_line = _id_of(e.get("id"))
		elif kind == "unheld" and actor == me and me >= 0 and _id_of(d.get("to")) == them and _id_of(d.get("line")) >= 0:
			var line := _id_of(d["line"])
			last_unheld = line
			if not turns.has(line):
				turns[line] = true
				out[line] = unheld_tag(str(d.get("why", "")) if d.get("why") is String else "")
		elif kind == "reply" and actor == them and them >= 0 and _id_of(d.get("with")) == me and str(d.get("held", "")) == "unheld":
			var rid := _id_of(e.get("id"))
			var turn := last_unheld if last_unheld >= 0 else last_line
			if rid < 0 or (turn >= 0 and turns.has(turn)):
				continue
			turns[turn if turn >= 0 else -1 - rid] = true
			out[rid] = UNHELD_REPLY_TAG
	return out


static func words_to(events: Array, heard_lines: Array, them: int, me: int) -> int:
	## How many times `them` has spoken to you, of what your body witnessed: their said/reply/voiced events to you,
	## and the heard lines from them to you that no such event already carries. The stage counts it to know an answer came.
	var n := 0
	var said := {}
	for e in events:
		var kind := str(e.get("kind", ""))
		if kind in ["said", "reply", "voiced"] and e.get("actor") != null and int(e["actor"]) == them and involves(e, me):
			n += 1
			said[str(e.get("data", {}).get("text" if kind == "said" else "says", ""))] = true
	for h in heard_lines:
		if int(h[1]) == them and int(h[2]) == me and not said.has(str(h[3])):
			n += 1
	return n


static func thinking(pending: Dictionary, offer_out: Dictionary, them: int, awaiting: Dictionary = {}) -> bool:
	## Whether something of yours waits on `them`: a line on its way to them, an offer they haven't answered, or
	## a line of yours they haven't answered yet (`awaiting`, ctl_inhabitant.awaiting_reply: a slow reply spans ticks).
	return int(pending.get("say_to", -1)) == them or offer_out.has(them) or awaiting.has(them)


static func expr_for(waiting: bool, sub: Dictionary, asks: Array, events: Array, them: int, me: int, now: int) -> String:
	## Their face (art.gd EXPR): thinking while your line or offer waits on them; happy after a word kept or made
	## good, or a gift, between you in the last HAPPY_TICKS; worried while a word is broken between you, or while
	## they wait on your answer to an ask; else neutral.
	if waiting:
		return "thinking"
	for e in events:
		if now - int(e.get("tick", 0)) > HAPPY_TICKS or not (involves(e, me) and involves(e, them)):
			continue
		var d: Dictionary = e.get("data", {})
		var kind := str(e.get("kind", ""))
		if kind in ["kept", "mended"] or (kind == "deal" and d.get("ok", false)) \
				or (kind == "receipt" and d.get("ok", false) and str(d.get("action", "")) in GIVE_ACTS):
			return "happy"
	for cid in sub:
		for c in sub[cid]:
			if str(c.get("state", "")) == "broken":
				return "worried"
	for q in asks:
		if int(q.get("from", -1)) == them:
			return "worried"
	return "neutral"


static func _offers(offer: Dictionary, act: String, them: int) -> bool:
	var to = offer.get(act, [])
	return to is Array and to.any(func(x): return int(x) == them)


static func ask_from(asks: Array, them: int) -> Dictionary:
	## Their ask waiting on your answer: the first from `them` in the view's asks, the one a yes or no answers (the
	## engine settles the first, Talk._answer), or {}.
	for q in asks:
		if q is Dictionary and _id_of(q.get("from")) == them and them >= 0:
			return q
	return {}


static func asked_question(asks: Array, them: int) -> String:
	## The question their say-back asks, on one line ("" for none, or for an ask that isn't a say-back): the first ask
	## from them, read as the HUD reads it (inhabit_ui.sayback_question).
	return Words.sayback_question(ask_from(asks, them))


static func wrap_rows(text: String, room: float, fs: int, font: Font = null) -> Array:
	## `text` broken between words into rows no wider than `room` at size `fs` (a word wider than that alone is a row).
	var f := font if font != null else ThemeDB.fallback_font
	var rows := []
	var row := ""
	for w in text.split(" ", false):
		var next: String = w if row == "" else row + " " + w
		if row != "" and f.get_string_size(next, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > room:
			rows.append(row)
			row = w
		else:
			row = next
	if row != "":
		rows.append(row)
	return rows


static func asked_line(asks: Array, them: int, room := 0.0, fs := ASKED_FS, font: Font = null) -> String:
	## The muted line over a say-back's chips: Asked: “<their question>”, cut between words, its … inside the closing
	## quote, to fit ASKED_LINES rows `room` wide (no room: ASKED_MAX characters). "" when their ask isn't a say-back
	## or has no question: never a pair of empty quotes.
	var question := asked_question(asks, them)
	if question == "":
		return ""
	var fits := func(s: String) -> bool:
		return s.length() <= ASKED_MAX if room <= 0.0 else wrap_rows(s, room, fs, font).size() <= ASKED_LINES
	var line := "Asked: \u201c%s\u201d" % question
	var words := question.split(" ", false)
	var n := words.size()
	while n > 1 and not fits.call(line):
		n -= 1
		line = "Asked: \u201c%s\u2026\u201d" % " ".join(words.slice(0, n)).rstrip(",;:-")
	return line


static func chips_for(offer: Dictionary, carried: Array, asks: Array, sub: Dictionary, them: int, me: int, hearing := true,
		buy_label := "", person_buttons := true) -> Array:
	## The chips under the thread: {label, act[, thing]}, only what the server offers with `them` now. Yes and No
	## to their ask ("Yes, that's it" and "No, not that" to a say-back, C-E1: the same agree and decline); a thing in
	## your hands; food or coin; buying a unit of what they make (economy-1, `buy_label` its words, where the server
	## offers it); making good a word you broke to them; a deal; and, while they can hear you, suggesting a meeting
	## (it fills the chat line, and sends nothing). When `person_buttons` is false (--words-only 1), no action chips
	## are shown; quiet starter lines stay because they are words.
	if not person_buttons:
		return []
	var out := []
	var q := ask_from(asks, them)
	if not q.is_empty():
		var back := str(q.get("action", "")) == SAYBACK
		out.append({"label": SAYBACK_YES if back else "Yes", "act": "agree"})
		out.append({"label": SAYBACK_NO if back else "No", "act": "decline"})
	if _offers(offer, "hand", them):
		var had := {}
		for c in carried:
			var kind := str(c.get("kind", ""))
			if kind != "" and not had.has(kind):
				had[kind] = true
				out.append({"label": "Hand %s" % kind, "act": "hand", "thing": int(c["id"])})
	if _offers(offer, "give_food", them):
		out.append({"label": "Give food", "act": "give_food"})
	if _offers(offer, "give_coin", them):
		out.append({"label": "Give coin", "act": "give_coin"})
	if buy_label != "" and _offers(offer, "buy_good", them):
		out.append({"label": buy_label, "act": "buy_good"})
	if _offers(offer, "settle", them):
		var broke := false
		for cid in sub:
			for c in sub[cid]:
				broke = broke or (str(c.get("state", "")) == "broken" and int(c.get("by", -1)) == me)
		if broke:
			out.append({"label": "Make good", "act": "settle"})
	if _offers(offer, "offer", them):
		out.append({"label": "Trade\u2026", "act": "offer"})
	if hearing:
		out.append({"label": "Suggest meeting", "act": "suggest"})
	return out


static func default_starters(sub: Dictionary, asks: Array, offer: Dictionary, them: int, me: int) -> Array:
	## The starters when no provider gives them: StoryThread.starters' own, with no thread and no name (one
	## source for their words), what stands between you first, then small talk.
	return StoryThread.starters({}, them, "", sub, asks, offer, {}, me)


static func buy_label_for(v: Dictionary, role: String, tbl) -> String:
	## The buy chip's words for a maker of `role`: "Buy 1 tools · 3 coin" at today's price; "Buy goods" for a
	## trade the table doesn't name; "" without goods.
	var t = tbl if tbl != null else GoodsTable.current
	if t == null or t.is_empty():
		return ""
	var gid: String = t.maker_good(role)
	if gid == "":
		return "Buy goods"
	return "Buy 1 %s · %d coin" % [t.label(gid, 1), GoodsTable.price(v, gid, t)]


static func suggest_line(places: Dictionary, me_pos: Vector2) -> String:
	## A meeting to suggest, at the landmark nearest your body: "Meet me at the plaza at dusk?"
	var best := "plaza"
	var far := INF
	for name in LANDMARKS:
		if places.has(name):
			var a: Array = places[name].get("anchor", places[name]["rect"])
			var d := me_pos.distance_to(Vector2(float(a[0]), float(a[1])))
			if d < far:
				far = d
				best = name
	return "Meet me %s at dusk?" % str(Promises.PLACES.get(best, "at the " + best))


static func strip_lines(lines: Array) -> Array:
	## The promise strip: at most STRIP_MAX lines, then how many more the journal has; or a quiet line for none.
	if lines.is_empty():
		return ["[color=#%s]No open promises between you.[/color]" % Look.PARCHMENT_MUTED.to_html(false)]
	var out: Array = lines.slice(0, STRIP_MAX).map(func(l): return Look.ink(str(l)))
	if lines.size() > STRIP_MAX:
		out.append("[color=#%s]+%d more in Journal (J)[/color]" % [Look.PARCHMENT_MUTED.to_html(false), lines.size() - STRIP_MAX])
	return out


func take_heard(m: Dictionary) -> void:
	## Words heard near you, kept (the last THREAD_MAX) for whomever the stage opens on.
	for x in m.get("lines", []):
		if str(x.get("to", "")) == "self" or x.get("who") == null:
			continue
		var to = x.get("to")
		heard.append([int(m.get("tick", 0)), int(x["who"]), int(to) if typeof(to) in [TYPE_INT, TYPE_FLOAT] else -1, str(x.get("text", ""))])
	if heard.size() > THREAD_MAX:
		heard = heard.slice(-THREAD_MAX)


static func echoes(sent_lines: Array, events: Array, heard_lines: Array, me: int, them: int, now: int) -> Array:
	## Your lines to `them` still on their way, [tick, text] each: those no said event of yours (nor a heard line
	## from you) carries yet, and not older than ECHO_TICKS. Drawing only: the event, when it comes, is the line.
	var out := []
	for x in sent_lines:
		if int(x[1]) != them or now - int(x[0]) > ECHO_TICKS:
			continue
		var landed := false
		for e in events:
			if str(e.get("kind", "")) == "said" and e.get("actor") != null and int(e["actor"]) == me \
					and int(e.get("tick", 0)) >= int(x[0]) and str(e.get("data", {}).get("text", "")) == str(x[2]):
				landed = true
				break
		for h in heard_lines:
			landed = landed or (int(h[1]) == me and int(h[0]) >= int(x[0]) and str(h[3]) == str(x[2]))
		if not landed:
			out.append([int(x[0]), str(x[2])])
	return out


func note_sent(to: int, text: String, tick: int) -> void:
	## Your line to `to` is on its way: the thread shows it now, beside "<Name> is thinking…", instead of after
	## the tick that says it (two ticks in a slow world). Its said event, when it comes, takes its place.
	sent.append([tick, to, text])
	if sent.size() > 8:
		sent = sent.slice(-8)
	_sent_ver += 1
	if is_open() and to == target_id:
		_refresh()


func drop_sent(to: int) -> void:
	## Your line to `to` wasn't said (refused, or nobody heard it): its early copy goes.
	var n := sent.size()
	sent = sent.filter(func(x): return int(x[1]) != to)
	if sent.size() != n:
		_sent_ver += 1
		if is_open() and to == target_id:
			_refresh()


# ---------------------------------------------------------------- the stage (3C Twilight Brackets + 3B Portrait Popup)

func _draw() -> void:
	Look.brackets(self, Rect2(Vector2.ZERO, size), Look.DOCK_BRACKET, 8.0, 14.0, 2.0)


func build() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	clip_contents = false
	grow_vertical = Control.GROW_DIRECTION_BEGIN
	grow_horizontal = Control.GROW_DIRECTION_BOTH
	add_theme_stylebox_override("panel", Look.dock_box(34.0, 24.0))
	mouse_filter = Control.MOUSE_FILTER_STOP
	visible = false

	# Three-column airy bottom dock: [portrait popup + identity] | [thread + starters + input] | [bare right verbs]
	_cols = HBoxContainer.new()
	_cols.clip_contents = false
	_cols.add_theme_constant_override("separation", 28)
	add_child(_cols)

	# Left column: top spacer hosts the 3B portrait popup breaking cleanly above the dock rail, name & role below
	_left = VBoxContainer.new()
	_left.clip_contents = false
	_left.custom_minimum_size = Vector2(132.0, 0.0)
	_left.alignment = BoxContainer.ALIGNMENT_BEGIN
	_left.add_theme_constant_override("separation", 3)
	_cols.add_child(_left)
	var fbox := FACE + 12.0
	_face_anchor = Control.new()
	_face_anchor.clip_contents = false
	_face_anchor.custom_minimum_size = Vector2(132.0, fbox - PORTRAIT_LIFT - 10.0)
	_face_anchor.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_left.add_child(_face_anchor)
	_face = Control.new()
	_face.size = Vector2(fbox, fbox)
	_face.position = Vector2((132.0 - fbox) / 2.0, -24.0 - PORTRAIT_LIFT)
	_face.z_index = 2
	_face.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	_face.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_face.draw.connect(_draw_face)
	_face_anchor.add_child(_face)
	_name = Label.new()
	_name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_name.add_theme_color_override("font_color", Look.DOCK_TEXT)
	_name.add_theme_font_override("font", Look.bold())
	_name.add_theme_font_size_override("font_size", Look.FS)
	_name.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_left.add_child(_name)
	_role = Label.new()
	_role.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_role.add_theme_color_override("font_color", Look.DOCK_DIM)
	_role.add_theme_font_size_override("font_size", Look.FS_SMALL - 1)
	_left.add_child(_role)
	_doing = Label.new()
	_doing.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_doing.add_theme_color_override("font_color", Color(Look.DOCK_DIM, 0.85))
	_doing.add_theme_font_size_override("font_size", Look.FS_SMALL - 2)
	_doing.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	_doing.max_lines_visible = 1
	_left.add_child(_doing)

	# Center column: promise strip (only when open promises exist), scrollable dialogue, starters, underlined input
	var mid := VBoxContainer.new()
	mid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	mid.add_theme_constant_override("separation", 7)
	_cols.add_child(mid)
	_strip = _rich(false)
	_strip.fit_content = false
	_strip.scroll_active = true
	_strip.custom_minimum_size = Vector2(0.0, 22.0)
	_strip_box = PanelContainer.new()
	var ssb := StyleBoxFlat.new()
	ssb.bg_color = Color(0, 0, 0, 0)
	ssb.border_width_bottom = 1
	ssb.border_color = Color(Look.DOCK_BRACKET, 0.28)
	ssb.content_margin_bottom = 5
	_strip_box.add_theme_stylebox_override("panel", ssb)
	_strip_box.visible = false
	_strip_box.add_child(_strip)
	mid.add_child(_strip_box)
	_thread = _rich(true)
	_thread.custom_minimum_size = Vector2(0.0, 36.0)
	mid.add_child(_thread)
	_thinking = Label.new()
	_thinking.add_theme_color_override("font_color", Look.WARM)
	_thinking.add_theme_font_size_override("font_size", Look.FS_SMALL)
	_thinking.visible = false
	mid.add_child(_thinking)
	_deal_head = Label.new()
	_deal_head.add_theme_color_override("font_color", Look.DOCK_BRACKET)
	_deal_head.add_theme_font_override("font", Look.bold())
	_deal_head.add_theme_font_size_override("font_size", Look.FS_SMALL + 1)
	_deal_head.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_deal_head.visible = false
	mid.add_child(_deal_head)
	_deal_scroll = ScrollContainer.new()
	_deal_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_deal_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	_deal_scroll.custom_minimum_size = Vector2(0.0, 62.0)
	_deal_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_deal_scroll.visible = false
	mid.add_child(_deal_scroll)
	_deal_chips = HFlowContainer.new()
	_deal_chips.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_deal_chips.add_theme_constant_override("h_separation", 14)
	_deal_chips.add_theme_constant_override("v_separation", 4)
	_deal_chips.visible = false
	_deal_scroll.add_child(_deal_chips)
	_starter_row = HFlowContainer.new()  # directly above _slot (test_convo.gd: get_index() == _slot.get_index() - 1)
	_starter_row.add_theme_constant_override("h_separation", 18)
	_starter_row.add_theme_constant_override("v_separation", 2)
	_starter_row.visible = false
	mid.add_child(_starter_row)
	_slot = Control.new()  # the chat line sits over this while the stage is open
	_slot.custom_minimum_size = Vector2(0, 34)
	_slot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_slot.draw.connect(func():
		_slot.draw_line(Vector2(0.0, _slot.size.y - 1.0), Vector2(_slot.size.x, _slot.size.y - 1.0), Look.DOCK_LINE, 1.0))
	mid.add_child(_slot)
	_hint = Label.new()
	_hint.text = "Enter to talk  ·  Esc to leave"
	_hint.add_theme_color_override("font_color", Look.DOCK_DIM)
	_hint.add_theme_font_size_override("font_size", Look.FS_SMALL)
	_hint.set_anchors_and_offsets_preset(Control.PRESET_CENTER_LEFT)
	_hint.offset_left = 2
	_slot.add_child(_hint)

	# Right column: quiet close button + right-aligned bare verbs (scrollable if many acts offered)
	_right = VBoxContainer.new()
	_right.custom_minimum_size = Vector2(152.0, 0.0)
	_right.add_theme_constant_override("separation", 4)
	_cols.add_child(_right)
	var close_b := Look.verb_button("×", false, HORIZONTAL_ALIGNMENT_RIGHT)
	close_b.add_theme_font_size_override("font_size", Look.FS + 2)
	close_b.tooltip_text = "Leave the conversation (Esc)"
	close_b.size_flags_horizontal = Control.SIZE_SHRINK_END
	close_b.pressed.connect(close)
	_right.add_child(close_b)
	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	_right.add_child(scroll)
	_chips = VBoxContainer.new()
	_chips.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_chips.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_chips.alignment = BoxContainer.ALIGNMENT_CENTER
	_chips.add_theme_constant_override("separation", 5)
	scroll.add_child(_chips)


static func _starter_box(hover: bool) -> StyleBoxFlat:
	## A starter: completely borderless bare text, gently lit on hover (quieter than Look.chip).
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(Look.DOCK_BRACKET, 0.08 if hover else 0.0)
	sb.set_border_width_all(0)
	sb.content_margin_left = 2
	sb.content_margin_right = 4
	sb.content_margin_top = 1
	sb.content_margin_bottom = 2
	return sb


static func starter_chip(i: int, label: String) -> Button:
	## Starter `i` (0-based) as quiet bare text, its key before its words: "1  Check in".
	var b := Button.new()
	b.text = "%d  %s" % [i + 1, label]
	b.focus_mode = Control.FOCUS_NONE
	for st in ["normal", "disabled", "focus"]:
		b.add_theme_stylebox_override(st, _starter_box(false))
	for st in ["hover", "pressed"]:
		b.add_theme_stylebox_override(st, _starter_box(true))
	b.add_theme_color_override("font_color", Look.DOCK_MUTED)
	b.add_theme_color_override("font_hover_color", Look.DOCK_TEXT)
	b.add_theme_color_override("font_pressed_color", Look.DOCK_BRACKET)
	b.add_theme_color_override("font_focus_color", Look.DOCK_MUTED)
	b.add_theme_font_size_override("font_size", Look.FS_SMALL)
	return b


func _rich(expand: bool) -> RichTextLabel:
	var r := RichTextLabel.new()
	r.bbcode_enabled = true
	r.fit_content = not expand
	r.scroll_active = expand
	r.focus_mode = Control.FOCUS_NONE
	r.selection_enabled = false
	r.add_theme_color_override("default_color", Look.DOCK_TEXT)
	r.add_theme_font_override("bold_font", Look.bold())
	r.add_theme_font_size_override("normal_font_size", Look.FS + 1 if expand else Look.FS_SMALL)
	r.add_theme_font_size_override("bold_font_size", Look.FS + 1 if expand else Look.FS_SMALL)
	r.add_theme_font_size_override("italics_font_size", Look.FS_SMALL + 1)
	r.add_theme_constant_override("line_separation", 6)
	if expand:
		r.size_flags_vertical = Control.SIZE_EXPAND_FILL
		r.scroll_following = true
	return r


static func dock_rect(view: Vector2) -> Rect2:
	## Bottom-docked twilight stage rectangle: generous side margins and breathing room off the foot.
	var margin_x := clampf(view.x * 0.095, DOCK_MARGIN_MIN, DOCK_MARGIN_MAX)
	var w := clampf(view.x - margin_x * 2.0, minf(view.x - 16.0, 480.0), 1040.0)
	var h := clampf(view.y * 0.28, DOCK_H_MIN, DOCK_H_MAX)
	h = minf(h, maxf(160.0, view.y - 120.0))
	var x := (view.x - w) / 2.0
	var y := view.y - h - DOCK_BOTTOM
	return Rect2(Vector2(x, y), Vector2(w, h))


static func verbs_width(dock_w: float, compact: bool, words_only := false, asked := false) -> float:
	## The verbs column's width: bare for --words-only 1; else 152 (116 on a narrow screen); and while a say-back's
	## question stands over its chips (C-E1), ASKED_SHARE of the dock up to ASKED_COL, never narrower than without it.
	if words_only:
		return 36.0
	var w := 116.0 if compact else 152.0
	return clampf(dock_w * ASKED_SHARE, w, maxf(w, ASKED_COL)) if asked else w


static func width_for(view_w: float) -> float:
	## Legacy side-sheet width helper (kept for callers & tests).
	if view_w < NARROW:
		return minf(maxf(300.0, view_w * 0.52), view_w - 230.0)
	return minf(clampf(view_w * 0.46, 420.0, 620.0), maxf(view_w - 28.0, 200.0))


static func e_heading(e_items: Array, them: int, near_to: int, names: Dictionary) -> String:
	## The heading over a plain E list on the stage: whom it is with, when its first pick is on whom you talk with
	## (or the one nearest), and its keys.
	var keys := "1\u2013%d, E to close" % e_items.size() if e_items.size() > 1 else "1, E to close"
	var on := int(e_items[0].get("target", -1)) if not e_items.is_empty() and typeof(e_items[0].get("target")) in [TYPE_INT, TYPE_FLOAT] else -1
	if on >= 0 and (on == them or on == near_to) and names.has(on):
		return "With %s (%s)" % [str(names[on]), keys]
	return "Here (%s)" % keys


func relayout() -> void:
	if not is_inside_tree():
		return
	var vp := get_viewport_rect().size
	if vp.x <= 0.0 or vp.y <= 0.0:
		return
	var r := dock_rect(vp)
	var compact := vp.x < 720.0
	var pad_x := 18.0 if compact else 34.0
	var pad_y := 16.0 if compact else 24.0
	add_theme_stylebox_override("panel", Look.dock_box(pad_x, pad_y))
	if _cols != null:
		_cols.add_theme_constant_override("separation", 14 if compact else 28)
	var lw := 104.0 if compact else 132.0
	var fbox := FACE + 12.0
	if _left != null:
		_left.custom_minimum_size = Vector2(lw, 0.0)
	if _face_anchor != null:
		_face_anchor.custom_minimum_size = Vector2(lw, fbox - PORTRAIT_LIFT - 10.0)
	if _face != null:
		_face.position = Vector2((lw - fbox) / 2.0, -pad_y - PORTRAIT_LIFT)
	if _right != null:
		var words_only := ctl != null and bool(ctl.get("words_only"))
		_right.custom_minimum_size = Vector2(verbs_width(r.size.x, compact, words_only, _asked_wide), 0.0)
	anchor_left = 0.0
	anchor_right = 0.0
	anchor_top = 0.0
	anchor_bottom = 0.0
	offset_left = r.position.x
	offset_top = r.position.y
	offset_right = r.end.x
	offset_bottom = r.end.y
	queue_redraw()


func is_open() -> bool:
	return visible and target_id >= 0


func open(id: int, focus_input: bool) -> void:
	## The stage on villager `id`. focus_input: the chat line takes the keys (Enter); else they stay with your
	## feet (a click), and Enter starts the line.
	if id < 0 or ctl == null:
		return
	var fresh := not visible or id != target_id
	var stall = ctl.get("stall")
	if stall != null and stall.is_open():
		stall.close()  # slice B: the stall's page and the stage share the right of the screen; one at a time
	var board = ctl.get("board")
	if board != null and board.is_open():
		board.close()  # Wave E C-EI: and the notice board's, whose keys 1 to 4 would otherwise take the starters' 1 to 3
	target_id = id
	_gone_at = -1.0
	if ctl.get("unprompted_by") != null and int(ctl.unprompted_by) == id:
		ctl.unprompted_by = -1  # they spoke to you first, and now you're with them
	if not visible:
		visible = true
		relayout()
		_hold_chat()
		if ctl.get("sfx") != null:
			ctl.sfx.play("talk_open")
	if fresh:
		_thread_key = ""
		_chip_key = ""
		_strip_key = ""
		_sig = []
		_was_thinking = false
		_their_n = -1
		print("convo: open %d" % id)
	_refresh()
	if focus_input:
		ctl._chat_focus()


func close() -> void:
	if not visible:
		return
	visible = false
	target_id = -1
	_let_chat_go()
	print("convo: close")
	if ctl.get("sfx") != null:
		ctl.sfx.play("talk_close")


func reset() -> void:
	## Wipe per-session conversation history and caches when a new welcome starts the session over.
	heard.clear()
	sent.clear()
	_sent_ver += 1
	_thread_key = ""
	_chip_key = ""
	_strip_key = ""
	_face_key = ""
	_sig = []
	_sig_view = null
	_sig_at = -1.0
	_was_thinking = false
	_their_n = -1
	starters = []
	_gone_at = -1.0
	var was_wide := _asked_wide
	_asked_wide = false
	if was_wide and visible:
		relayout()  # C-E1b: the verbs column narrows with the question (else _build_chips, seeing it narrow, never does)
	if _thread != null:
		_thread.text = ""
	if _strip != null:
		_strip.text = ""
	if _strip_box != null:
		_strip_box.visible = false
	if visible and ctl != null and ctl.client != null:
		if target_id == int(ctl.client.me.get("id", -1)):
			close()
		elif not ctl.client.view.is_empty() and target_id >= 0:
			_refresh()


func _hold_chat() -> void:
	## The chat line moves into the stage's foot as a clean bottom-hairline rail; the log stays in the thread.
	var chat: Control = ctl.ui["chat"]
	_saved = {"al": chat.anchor_left, "ar": chat.anchor_right, "at": chat.anchor_top, "ab": chat.anchor_bottom,
			"ol": chat.offset_left, "or": chat.offset_right, "ot": chat.offset_top, "ob": chat.offset_bottom}
	if ctl.ui.has("chat_row"):
		var row: PanelContainer = ctl.ui["chat_row"]
		_saved_row_sb = row.get_theme_stylebox("panel")
		var rail := StyleBoxFlat.new()
		rail.bg_color = Color(0, 0, 0, 0)
		rail.set_border_width_all(0)
		rail.border_width_bottom = 1
		rail.border_color = Look.DOCK_BRACKET
		rail.content_margin_left = 2
		rail.content_margin_right = 2
		rail.content_margin_top = 4
		rail.content_margin_bottom = 4
		row.add_theme_stylebox_override("panel", rail)
	ctl.ui["chat_back"].visible = false
	_place_chat()


func _let_chat_go() -> void:
	var chat: Control = ctl.ui["chat"]
	if not _saved.is_empty():
		chat.anchor_left = _saved["al"]
		chat.anchor_right = _saved["ar"]
		chat.anchor_top = _saved["at"]
		chat.anchor_bottom = _saved["ab"]
		chat.offset_left = _saved["ol"]
		chat.offset_right = _saved["or"]
		chat.offset_top = _saved["ot"]
		chat.offset_bottom = _saved["ob"]
	if ctl.ui.has("chat_row") and _saved_row_sb != null:
		(ctl.ui["chat_row"] as PanelContainer).add_theme_stylebox_override("panel", _saved_row_sb)
	_saved_row_sb = null
	_saved = {}
	ctl.ui["chat_back"].visible = true
	if ctl.has_method("layout") and get_viewport() != null:
		ctl.layout(get_viewport_rect().size.x)


func _place_chat() -> void:
	var chat: Control = ctl.ui["chat"]
	var r := _slot.get_global_rect()
	if r.size.x <= 0.0:
		return
	var want := [0.0, 0.0, 0.0, 0.0, r.position.x, r.end.x, r.position.y, r.end.y]
	var now := [chat.anchor_left, chat.anchor_right, chat.anchor_top, chat.anchor_bottom, chat.offset_left, chat.offset_right,
			chat.offset_top, chat.offset_bottom]
	if want != now:
		chat.anchor_left = 0.0
		chat.anchor_right = 0.0
		chat.anchor_top = 0.0
		chat.anchor_bottom = 0.0
		chat.offset_left = r.position.x
		chat.offset_right = r.end.x
		chat.offset_top = r.position.y
		chat.offset_bottom = r.end.y


func _process(_delta: float) -> void:
	if not visible or ctl == null or ctl.client == null:
		return
	if ctl.client.view.is_empty():
		return
	var now := Time.get_ticks_msec() / 1000.0
	if ctl.hearers().has(target_id):
		_gone_at = -1.0
	elif _gone_at < 0.0:
		_gone_at = now
	elif now - _gone_at > GONE_S:
		close()
		return
	_place_chat()
	_hint.visible = not ctl.chat_open
	# Only when something it shows could have changed (a WebGL frame spent on rebuilding the same thread and chips
	# sixty times a second was the talk's jank): a new view, tick, event, line, promise, wait or list; and twice a
	# second whatever happens, for anything the signature misses.
	var v: Dictionary = ctl.client.view
	var sig := _signature()
	if sig != _sig or not is_same(v, _sig_view) or now - _sig_at >= FULL_S:
		_sig = sig
		_sig_view = v
		_sig_at = now
		_refresh()
	if _thinking.visible:
		_thinking.modulate.a = 0.6 + 0.4 * sin(now * 4.0)


func _welcome_ver() -> int:
	if ctl == null:
		return 0
	var n = ctl.get("_welcome_n")
	return int(n) if n != null else 0


func _signature() -> Array:
	var v: Dictionary = ctl.client.view
	return [target_id, int(v.get("tick", -1)), ctl.client.seen_events.size(), heard.size(), ctl.promises_at,
			str(ctl.pending.get("id", "")), ctl.pending.is_empty(), ctl.offer_out.size(), _awaiting().has(target_id), ctl.e_items.size(), ctl.e_head,
			ctl.e_sofar, str(ctl.armed.get("action", "")), int(ctl.armed.get("target", -2)), ctl.hearers().has(target_id),
			str(ctl.doing.get(target_id, "")), _sent_ver, bool(ctl.get("words_only")), _welcome_ver()]


func _awaiting() -> Dictionary:
	## The controller's lines still waiting on an answer (ctl_inhabitant.awaiting_reply); {} where it keeps none.
	var a = ctl.get("awaiting_reply")
	return a if a is Dictionary else {}


func _refresh() -> void:
	var v: Dictionary = ctl.client.view
	var me_id := int(ctl.client.me.get("id", -1))
	var them := target_id
	var now := int(v.get("tick", 0))
	var who := str(ctl.names.get(them, "Someone"))
	_name.text = who
	var role := str(ctl.roles.get(them, ""))
	_role.text = role
	_role.visible = role != ""
	var doing := str(ctl.doing.get(them, ""))
	_doing.text = doing.left(1).to_upper() + doing.substr(1) if doing != "" else ("Here with you" if ctl.hearers().has(them) else "Out of earshot")
	var sub := sub_book(ctl.promises, them)
	var waiting := thinking(ctl.pending, ctl.offer_out, them, _awaiting())
	if waiting != _was_thinking:
		print(("convo: thinking %d" if waiting else "convo: answered %d") % them)
		_was_thinking = waiting
	_thinking.visible = waiting
	_thinking.text = "%s is thinking\u2026" % who.split(" ")[0]
	var seen: Array = ctl.client.seen_events
	var recent: Array = seen.slice(maxi(0, seen.size() - 200))
	expr = expr_for(waiting, sub, v.get("asks", []), recent, them, me_id, now)
	var wel := _welcome_ver()
	var key := "%d|%d|%d|%d|%d|%d|%d" % [wel, them, seen.size(), heard.size(), ctl.promises_at, _sent_ver, now]
	if key != _thread_key:
		_thread_key = key
		_thread.text = "\n".join(_thread_lines(them))
		var n := words_to(ctl.client.seen_events, heard, them, me_id)
		if _their_n >= 0 and n > _their_n:
			print("convo: reply %d" % them)  # web_convo_smoke.js waits on it: an answer, not just your line gone
		_their_n = n
	var skey := JSON.stringify([wel, them, now, ctl.promises_at])
	if skey != _strip_key:
		_strip_key = skey
		var plines := Promises.lines(sub, me_id, ctl.names, now)
		_strip_box.visible = not plines.is_empty()
		if not plines.is_empty():
			var dock_lines: Array = plines.slice(0, STRIP_MAX).map(func(l): return Look.dock_ink(str(l)))
			if plines.size() > STRIP_MAX:
				dock_lines.append("[color=#%s]+%d more in Journal (J)[/color]" % [Look.DOCK_DIM.to_html(false), plines.size() - STRIP_MAX])
			_strip.custom_minimum_size = Vector2(0.0, 22.0 if dock_lines.size() == 1 else 40.0)
			_strip.text = "\n".join(dock_lines)
		else:
			_strip.text = ""
	var fkey := "%d|%s" % [them, expr]
	if fkey != _face_key:  # the face is drawn again only when it changes
		_face_key = fkey
		_face.queue_redraw()
	var buy := buy_label_for(v, str(ctl.roles.get(them, "")), ctl.get("goods_tbl"))
	var chips := chips_for(v.get("offer", {}), v.get("carried", []), v.get("asks", []), sub, them, me_id, ctl.hearers().has(them),
			buy, not bool(ctl.get("words_only")))
	# C-E1: a say-back's question over its chips, while its entry stands in view.asks (C7: its leaving closes it)
	var room := _asked_room()
	var asked := asked_line(v.get("asks", []), them, room) if chips.any(func(c): return str(c["act"]) == "agree") else ""
	var has_e: bool = not ctl.e_items.is_empty()
	starters = starters_for(v, sub, me_id) if ctl.hearers().has(them) and not waiting and ctl.pending.is_empty() and not has_e else []
	var typing := bool(ctl.get("chat_open"))
	var ckey := JSON.stringify([chips, has_e, ctl.e_items.map(func(x): return str(x["label"])) if has_e else [],
			ctl.e_head, ctl.e_sofar, ctl.armed, ctl.pending.is_empty(), starters, typing, asked, room])
	if ckey != _chip_key:
		_chip_key = ckey
		_build_chips(chips, has_e, asked)


func starters_for(v: Dictionary, sub: Dictionary, me_id: int) -> Array:
	## The starters for whom the stage is open on: the provider's, when one is set, else default_starters; at most
	## STARTERS_MAX, each with words to say.
	var asks: Array = v.get("asks", [])
	var offer: Dictionary = v.get("offer", {})
	var got = []
	if starter_provider.is_valid():
		got = starter_provider.call(target_id, str(ctl.names.get(target_id, "")), sub, asks, offer, v, me_id)
	else:
		got = default_starters(sub, asks, offer, target_id, me_id)
	if not (got is Array):
		return []
	var out := []
	for x in got:
		if typeof(x) == TYPE_DICTIONARY and str(x.get("text", "")).strip_edges() != "" and out.size() < STARTERS_MAX:
			out.append({"label": str(x.get("label", x["text"])), "text": str(x["text"])})
	return out


func starter(i: int) -> bool:
	## Says starter `i` (0-based) to them now, through the controller's say. False with no such starter shown.
	if not is_open() or i < 0 or i >= starters.size():
		return false
	ctl.say_to_target(target_id, str(starters[i]["text"]))
	_chip_key = ""
	_sig = []
	return true


func starter_key(ev: InputEvent, line_text: String) -> bool:
	## 1, 2 or 3 says that starter while the stage is open, the chat line empty and no E list (a deal's picks keep
	## their 1 to 9). True when the key was taken.
	if not (ev is InputEventKey and ev.pressed and not ev.echo) or ev.ctrl_pressed or ev.meta_pressed or ev.alt_pressed or ev.shift_pressed:
		return false
	var i := -1
	for k in STARTERS_MAX:
		if ev.keycode in [KEY_1 + k, KEY_KP_1 + k]:
			i = k
	if i < 0 or line_text != "" or not ctl.e_items.is_empty():
		return false
	return starter(i)


static func shown_events(evs: Array, me: Dictionary, names: Dictionary, kinds: Dictionary, cues: Dictionary) -> Array:
	## C-E1b: the last THREAD_MAX of `evs` (filter_events') that draw a line in the thread, oldest first, each
	## [event, line]. One that draws none takes no row from those that do: an unheld (it only tags the line it names,
	## so 40 unheld turns still leave THREAD_MAX lines) or a yes to a bare promise, which moved nothing.
	var kept := []
	for i in range(evs.size() - 1, -1, -1):
		if kept.size() >= THREAD_MAX:
			break
		var e = evs[i]
		if not (e is Dictionary) or str(e.get("kind", "")) == "unheld":
			continue  # never a line of its own (thread_line): no need to draw it to know
		var line := thread_line(e, me, names, kinds, cues)
		if line != "":
			kept.append([e, line])
	kept.reverse()
	return kept


func _thread_lines(them: int) -> Array:
	## The thread: the events between you and the words heard from or to them, by tick, a heard line that
	## repeats an event's words left out.
	var me: Dictionary = ctl.client.me
	var me_id := int(me.get("id", -1))
	var rows := []
	var said := {}
	var evs := filter_events(ctl.client.seen_events, me_id, them)
	var cues := unheld_cues(evs, me_id, them)  # C-E1: your lines that held nothing (and G2's marked replies), one a turn
	for x in shown_events(evs, me, ctl.names, ctl.kinds, cues):  # C-E1b: cues from every event, then rows only for lines
		var e: Dictionary = x[0]
		rows.append([int(e.get("tick", 0)), rows.size(), x[1]])
		var d: Dictionary = e.get("data", {})
		said[str(d.get("text" if str(e["kind"]) == "said" else "says", ""))] = true
	for e in goods_events(ctl.client.seen_events, me_id, them):  # economy-1: a buy from them, or none to sell
		var line := GoodsTable.describe_event(e, me_id, ctl.names, ctl.get("goods_tbl"))
		if line != "":
			rows.append([int(e.get("tick", 0)), rows.size(), "[color=#%s][i]%s[/i][/color]" % [Look.DOCK_MUTED.to_html(false),
					line.replace("[", "[lb]")]])
	var fail_agrees := _failed_agrees(ctl.client.seen_events, me_id, them)
	for e in ledger_receipts(ctl.client.seen_events, me_id, them):  # P2: quiet ledger lines for gifts, yes/no and settles
		var fa := {}
		var eid_key := "id:%d" % int(e.get("id", -1))
		var tk_key := "tick:%d" % int(e.get("tick", -1))
		if fail_agrees.has(eid_key):
			fa[eid_key] = fail_agrees[eid_key]
		elif fail_agrees.has(tk_key):
			fa[them] = fail_agrees[tk_key]
		var line := LedgerCue.convo_receipt_line(e, me_id, ctl.names, ctl.kinds, fa)
		if line != "":
			rows.append([int(e.get("tick", 0)), rows.size(), "[color=#%s][i]%s[/i][/color]" % [Look.DOCK_MUTED.to_html(false),
					line.replace("[", "[lb]")]])
	for h in heard:
		if (int(h[1]) == them or int(h[2]) == them) and not said.has(str(h[3])):
			var name := "You" if int(h[1]) == me_id else str(ctl.names.get(int(h[1]), "Someone"))
			rows.append([int(h[0]), rows.size(), "[b]%s[/b]  \u201c%s\u201d" % [name.replace("[", "[lb]"), str(h[3]).replace("[", "[lb]")]])
	for x in echoes(sent, ctl.client.seen_events, heard, me_id, them, int(ctl.client.view.get("tick", 0))):
		rows.append([int(x[0]), rows.size(), "[color=#%s][b]You[/b][/color]  \u201c%s\u201d" % [Look.DOCK_BRACKET.to_html(false),
				str(x[1]).replace("[", "[lb]")]])
	rows.sort_custom(func(a, b): return a[0] < b[0] or (a[0] == b[0] and a[1] < b[1]))
	if rows.is_empty():
		return ["[color=#%s][i]Nothing has passed between you yet. Say something.[/i][/color]" % Look.DOCK_DIM.to_html(false)]
	var per_day: int = ctl.client.ticks_per_day()
	var now := int(ctl.client.view.get("tick", 0))
	return rows.map(func(r): return "[color=#%s]%s[/color]  %s" % [Look.DOCK_DIM.to_html(false),
			row_stamp(int(r[0]), now, per_day), r[2]])


static func row_stamp(tick: int, now: int, per_day: int) -> String:
	## A thread row's time (playtest §3.5): "14:20" for today's, "Yesterday 14:20" for the day before's, "Day 3 14:20"
	## for any earlier one, so a line from an earlier day never reads as this afternoon's.
	var pd := maxi(1, per_day)
	var hm := Words.clock(maxi(0, tick), pd).split(", ")[1]
	var ago := floori(float(maxi(0, now)) / pd) - floori(float(maxi(0, tick)) / pd)
	if ago <= 0:
		return hm
	if ago == 1:
		return "Yesterday " + hm
	return "Day %d %s" % [floori(float(maxi(0, tick)) / pd) + 1, hm]


func _asked_room() -> float:
	## How wide the say-back's question may run: the verbs column as it is while the question shows, less its scroll bar.
	var vp := get_viewport_rect().size if is_inside_tree() else Vector2.ZERO
	var w := verbs_width(dock_rect(vp).size.x, vp.x < 720.0, false, true) if vp.x > 0.0 and vp.y > 0.0 else ASKED_COL
	return maxf(48.0, w - ASKED_PAD)


func _build_chips(chips: Array, has_e: bool, asked := "") -> void:
	for box in [_chips, _deal_chips]:
		for c in box.get_children():
			box.remove_child(c)
			c.queue_free()
	if (asked != "") != _asked_wide:  # C-E1: the verbs column widens for the question, and narrows again as it goes
		_asked_wide = asked != ""
		if visible:
			relayout()
	if asked != "":  # C-E1: muted, over the say-back's Yes and No, in at most ASKED_LINES rows (asked_line cut it)
		var head := Label.new()
		head.name = "Asked"
		head.text = "\n".join(wrap_rows(asked, _asked_room(), ASKED_FS))
		head.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		head.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS  # a row the column can't hold ends in …, never widens it
		head.max_lines_visible = ASKED_LINES
		head.add_theme_color_override("font_color", Look.DOCK_MUTED)
		head.add_theme_font_size_override("font_size", ASKED_FS)
		head.tooltip_text = asked_question(ctl.client.view.get("asks", []), target_id)
		head.mouse_filter = Control.MOUSE_FILTER_PASS  # its tooltip; it takes no keys
		_chips.add_child(head)
	_deal_head.visible = has_e
	_deal_scroll.visible = has_e
	_deal_chips.visible = has_e
	if has_e != _had_e:
		_had_e = has_e
		if visible:
			relayout()
	if has_e:  # any active E list (deal terms or plain Here list) renders in the stage so it is never hidden under it
		var is_deal := str(ctl.e_head) != ""
		if is_deal:
			_deal_head.text = (str(ctl.e_sofar) + "\n" if str(ctl.e_sofar) != "" else "") + str(ctl.e_head)
		else:
			var near = ctl.get("near_to")
			_deal_head.text = e_heading(ctl.e_items, target_id, int(near) if near != null else -1, ctl.names)
		for i in ctl.e_items.size():
			var b := Look.verb_button("%d  %s" % [i + 1, str(ctl.e_items[i]["label"])], i == 0, HORIZONTAL_ALIGNMENT_LEFT)
			b.pressed.connect(func(): ctl._e_pick(i))
			_deal_chips.add_child(b)
		if is_deal:
			var back := Look.verb_button("Back", false, HORIZONTAL_ALIGNMENT_LEFT)
			back.pressed.connect(func(): ctl._deal_back())
			_deal_chips.add_child(back)
		else:
			var done := Look.verb_button("Close", false, HORIZONTAL_ALIGNMENT_LEFT)
			done.pressed.connect(func():
				ctl.e_items = []
				_chip_key = ""
				_sig = [])
			_deal_chips.add_child(done)
	var busy: bool = not ctl.pending.is_empty()
	var primary_idx := 0
	for i in chips.size():
		if str(chips[i].get("act", "")) in ["agree", "settle", "offer"]:
			primary_idx = i
			break
	for i in chips.size():
		var c: Dictionary = chips[i]
		var act := str(c["act"])
		var label := str(c["label"])
		if act in GIVE_ACTS and str(ctl.armed.get("action", "")) == act and int(ctl.armed.get("target", -2)) == target_id \
				and int(ctl.armed.get("thing", -1)) == int(c.get("thing", -1)):
			label += "  (press again)"  # C3: armed, the second press gives
		var b := Look.verb_button(label, i == primary_idx, HORIZONTAL_ALIGNMENT_RIGHT)
		b.size_flags_horizontal = Control.SIZE_SHRINK_END
		b.disabled = busy and act != "suggest" and act != "offer"
		b.pressed.connect(_chip.bind(c))
		_chips.add_child(b)
	for c in _starter_row.get_children():
		_starter_row.remove_child(c)
		c.queue_free()
	_starter_row.visible = not starters.is_empty()
	var show_keys := not starters.is_empty() and not bool(ctl.get("chat_open"))
	var keys := "" if not show_keys else ("1" if starters.size() == 1 else "1\u2013%d" % starters.size()) + " to start  ·  "
	_hint.text = "Enter to talk  ·  %sEsc to leave" % keys
	for i in starters.size():
		var b := starter_chip(i, str(starters[i]["label"]))
		b.tooltip_text = str(starters[i]["text"])
		b.pressed.connect(starter.bind(i))
		_starter_row.add_child(b)


func _chip(c: Dictionary) -> void:
	## A chip pressed: the act goes through the controller's own paths, as a key or a button would send it.
	var them := target_id
	var who := str(ctl.names.get(them, "them"))
	match str(c["act"]):
		"agree", "decline":
			ctl._answer_ask(str(c["act"]) == "agree", them)
		"offer":
			ctl.deal = {"to": them}
			ctl._deal_show()
		"suggest":
			ctl.ui["talk_line"].text = suggest_line(ctl.client.places, ctl.me_tiles())
			ctl._chat_focus()
		"hand":
			ctl._choose("hand", them, "", str(Words.THING_HAND.get(str(c["label"]).trim_prefix("Hand "), "Hand it to %s")) % who,
					int(c.get("thing", -1)))
		_:
			ctl._choose(str(c["act"]), them, "", Words.action_label(str(c["act"]), who))
	_chip_key = ""
	_sig = []


func _draw_face() -> void:
	## 3B portrait popup framed in alpine twilight slate + pale-gold hairline, breaking cleanly above the dock rail.
	var outer := Rect2(Vector2.ZERO, _face.size)
	var frame := StyleBoxFlat.new()
	frame.bg_color = Look.PORTRAIT_BG
	frame.border_color = Look.DOCK_INK
	frame.set_border_width_all(4)
	frame.set_corner_radius_all(0)
	frame.shadow_color = Color(0.03, 0.05, 0.09, 0.42)
	frame.shadow_size = 10
	frame.shadow_offset = Vector2(0, 5)
	_face.draw_style_box(frame, outer)
	_face.draw_rect(outer.grow(1.0), Color(Look.DOCK_BRACKET, 0.85), false, 1.5)
	var r := Rect2(Vector2(6, 6), Vector2(FACE, FACE))
	if target_id >= 0 and ctl != null:
		Art.portrait(_face, r, str(ctl.roles.get(target_id, "")), target_id, int(Art.EXPR.get(expr, 0)))
