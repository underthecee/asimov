# Headless, no server:  godot --headless --path client/godot --script res://tests/test_ledger_cue.gd
# P2 words-only ledger cues (ledger_cue.gd, convo_stage.gd): quiet confirmations when a line or act creates,
# updates or settles a promise or gift (contract, missed, kept, mended, breach, deal, and give/yes-no/settle
# receipts — including Engine 98 typed-act receipts). Pure functions over events and viewport rects.
extends SceneTree

const Card := preload("res://scripts/onboard_card.gd")
const Promises := preload("res://scripts/promise_list.gd")
const LedgerCue := preload("res://scripts/ledger_cue.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")

const DAY := 144
const FONT_HAS := "·…—–“”−’›×•"
const NAMES := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi", 6: "Cal Vota"}

var bad := []
var seen := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func cue(evs: Array, kinds := {}) -> Array:
	var out := LedgerCue.from_events(evs, 1, NAMES, kinds, DAY)
	for x in out:
		seen.append(x)
	return out


func test_payments() -> void:
	var contract := {"id": 12, "tick": 30, "kind": "contract", "actor": 4, "data": {"parties": [4, 1], "clauses": [
		{"by": 1, "to": 4, "what": {"coin": 7}, "due": 108},
		{"by": 4, "to": 1, "what": {"food": 1, "coin": 5}, "due": 72}]}}
	# The incoming food count is stripped. Only the portion paid toward the promise is known.
	var food := {"id": 13, "tick": 31, "kind": "receipt", "actor": 4, "data": {"action": "give_food", "to": 1,
			"ok": true, "why": "paid", "toward": [12, 1], "pays": 1}}
	var coin := {"id": 14, "tick": 32, "kind": "receipt", "actor": 4, "data": {"action": "give_coin", "to": 1,
			"ok": true, "why": "paid", "toward": [12, 1], "coin": 3, "pays": 3}}
	var events := [contract, food, coin]
	var book := {}
	for e in events:
		Promises.take(book, e, 1)
	check(book[12][1].what == {"coin": 2} and book[12][0].what == {"coin": 7}, "wrong clause balance")
	check(Card.stakes(events, 1).owed[0].what == {"coin": 2}, "objective still shows original debt")
	check(contract.data.clauses[1].what == {"food": 1, "coin": 5}, "mutated source event")
	check(ConvoStage.ledger_receipts(events, 1, 4) == [food, coin], "payments missing in conversation")
	var line := LedgerCue.convo_receipt_line(food, 1, NAMES)
	check("paid you 1 food" in line and "gift" not in line, "unknown surplus invented or payment missing: " + line)
	check("paid you 3 coin" in LedgerCue.Words.goods_line(coin, {"id": 1}, NAMES), "payment missing in goods feed")
	var breach := {"id": 15, "tick": 72, "kind": "breach", "actor": 4, "data": {"contract": 12, "clause": 1, "to": 1,
			"owed": {"food": 1, "coin": 5}}}
	var gift := coin.duplicate(true)
	gift.data = {"action": "give_coin", "ok": true, "to": 1, "why": "gave", "coin": 2}
	Promises.take(book, gift, 1)
	check(book[12][1].what == {"coin": 2}, "ordinary gift repaid a debt")
	Promises.take(book, breach, 1)
	check("2 coin is still owed" in str(Promises.lines(book, 1, NAMES, 72)), "breach reset prior payments")
	var last := coin.duplicate(true)
	last.id = 16
	last.tick = 74
	last.data.pays = 2
	Promises.take(book, last, 1)
	line = LedgerCue.convo_receipt_line(last, 1, NAMES)
	check("paid you 2 coin" in line and "1 coin" in line and "gift" in line, "wrong surplus: " + line)
	check(book[12][1].state == "broken" and "awaiting confirmation" in str(Promises.lines(book, 1, NAMES, 74)),
			"receipt closed promise before confirmation")
	var closed := {"id": 17, "tick": 74, "kind": "mended", "actor": 4, "data": {"contract": 12, "clause": 1,
			"to": 1, "gives": {"food": 1, "coin": 5}, "payments": [13, 14, 16], "breach": 15}}
	Promises.take(book, closed, 1)
	check("paid in full" in str(Promises.lines(book, 1, NAMES, 74)), "journal missed payoff")
	for kind in ["kept", "mended"]:
		closed.kind = kind
		check("paid in full" in LedgerCue.Words.describe(closed, {"id": 1}, NAMES)
				and "paid in full" in str(cue([closed])), "confirmation described as another transfer")


func _init() -> void:
	test_payments()
	# 1. Contract created: you owe, they owe, visit, and bystander ignored.
	var c_owe := {"id": 10, "tick": 30, "kind": "contract", "actor": 1, "data": {"parties": [1, 4], "clauses": [
		{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 3}, "due": 108, "state": "open"}]}}
	var r := cue([c_owe])
	check(r.size() == 1 and r[0]["tone"] == "promise" and r[0]["who"] == 4
			and "you owe Ari 3 coin by dusk" in r[0]["text"], "contract owe: " + str(r))

	var c_owed := {"id": 11, "tick": 30, "kind": "contract", "actor": 4, "data": {"parties": [4, 1], "clauses": [
		{"by": 4, "to": 1, "kind": "hand", "what": {"food": 2}, "due": 72, "state": "open"}]}}
	r = cue([c_owed])
	check(r.size() == 1 and r[0]["tone"] == "promise" and "Ari owes you 2 food by noon" in r[0]["text"],
			"contract owed: " + str(r))

	var c_visit := {"id": 12, "tick": 30, "kind": "contract", "actor": 5, "data": {"parties": [5, 1], "clauses": [
		{"by": 5, "to": 1, "kind": "come", "what": {}, "due": DAY + 108, "state": "open"}]}}
	r = cue([c_visit])
	check(r.size() == 1 and "Bo owes you a visit" in r[0]["text"], "contract visit: " + str(r))
	var planned := c_visit.duplicate(true)
	var clause: Dictionary = planned.data.clauses[0]
	clause.merge({"at": 108, "place": "woods", "time": "dusk", "due": 114}, true)
	check("in the woods at dusk today" in cue([planned])[0].text, "cue used expiry instead of meeting")
	clause.erase("time")
	for window in ["hour", "day", "soon"]:
		clause.tw = window
		clause.due = DAY + 130 if window == "soon" else 114
		var book := {}
		LedgerCue.Promises.take(book, planned, 1)
		var words := LedgerCue.Promises.by(book[12][0], 30)
		var expected := {"hour": "at 18:00 today", "day": "some time today", "soon": "by bedtime tomorrow"}
		check(words == "in the woods " + expected[window] and words in cue([planned])[0].text, "wrong window: " + words)


	var c_other := {"id": 13, "tick": 30, "kind": "contract", "actor": 4, "data": {"parties": [4, 5], "clauses": [
		{"by": 4, "to": 5, "kind": "hand", "what": {"food": 1}, "due": 72, "state": "open"}]}}
	check(cue([c_other]).is_empty(), "bystander contract gave a cue")

	# 2. Updated (missed), settled (kept, mended), and broken (breach).
	var missed := {"id": 14, "tick": 72, "kind": "missed", "actor": 1, "data": {"contract": 10, "clause": 0, "to": 4, "due": 108}}
	r = cue([missed])
	check(r.size() == 1 and r[0]["tone"] == "promise" and "Ari" in r[0]["text"] and "dusk" in r[0]["text"],
			"missed: " + str(r))

	var kept_mine := {"id": 15, "tick": 80, "kind": "kept", "actor": 1, "data": {"contract": 10, "clause": 0, "to": 4, "gives": {"coin": 3}}}
	r = cue([kept_mine])
	check(r.size() == 1 and r[0]["tone"] == "good" and "handed Ari 3 coin" in r[0]["text"], "kept mine: " + str(r))

	var kept_theirs := {"id": 16, "tick": 80, "kind": "kept", "actor": 4, "data": {"contract": 11, "clause": 0, "to": 1, "gives": {"food": 2}}}
	r = cue([kept_theirs])
	check(r.size() == 1 and r[0]["tone"] == "good" and "Ari handed you 2 food" in r[0]["text"], "kept theirs: " + str(r))

	var kept_come := {"id": 17, "tick": 80, "kind": "kept", "actor": 5, "data": {"contract": 12, "clause": 0, "to": 1, "gives": {}}}
	r = cue([kept_come])
	check(r.size() == 1 and r[0]["tone"] == "good" and "Bo came" in r[0]["text"], "kept come: " + str(r))

	var mended := {"id": 18, "tick": 90, "kind": "mended", "actor": 1, "data": {"contract": 10, "clause": 0, "to": 4, "gives": {"coin": 3}}}
	r = cue([mended])
	check(r.size() == 1 and r[0]["tone"] == "good" and "Word made good" in r[0]["text"] and "3 coin" in r[0]["text"],
			"mended: " + str(r))

	var breach_mine := {"id": 19, "tick": 108, "kind": "breach", "actor": 1, "data": {"contract": 10, "clause": 0, "to": 4, "owed": {"coin": 3}}}
	r = cue([breach_mine])
	check(r.size() == 1 and r[0]["tone"] == "bad" and "Promise broken" in r[0]["text"] and "3 coin" in r[0]["text"],
			"breach mine: " + str(r))

	var breach_theirs := {"id": 20, "tick": 108, "kind": "breach", "actor": 4, "data": {"contract": 11, "clause": 0, "to": 1, "owed": {"food": 2}}}
	r = cue([breach_theirs])
	check(r.size() == 1 and r[0]["tone"] == "bad" and "Ari broke their word" in r[0]["text"], "breach theirs: " + str(r))

	# 3. Gives, typed yes/no, settle dedup, and failed typed give receipts (Engine 98 PR 215 shape).
	var g_coin := {"id": 21, "tick": 91, "kind": "receipt", "actor": 1, "data": {"action": "give_coin", "to": 4, "ok": true, "why": "gave", "coin": 2}}
	r = cue([g_coin])
	check(r.size() == 1 and r[0]["tone"] == "good" and r[0]["text"] == "Gave Ari 2 coin", "give_coin: " + str(r))

	var g_food_in := {"id": 22, "tick": 92, "kind": "receipt", "actor": 4, "data": {"action": "give_food", "to": 1, "ok": true, "why": "gave", "food": 1}}
	r = cue([g_food_in])
	check(r.size() == 1 and r[0]["tone"] == "good" and r[0]["text"] == "Ari gave you 1 food", "give_food in: " + str(r))

	# stripped count on another villager's receipt (main strips food count): says "food", never invents "1 food"
	var g_food_stripped := {"id": 220, "tick": 92, "kind": "receipt", "actor": 4, "data": {"action": "give_food", "to": 1, "ok": true, "why": "gave"}}
	r = cue([g_food_stripped])
	check(r.size() == 1 and r[0]["text"] == "Ari gave you food", "give_food stripped count: " + str(r))

	# F1: a walking give step first logs an ok `started` receipt with no `to` and nothing moved — must not cue.
	var g_started_food := {"id": 221, "tick": 92, "kind": "receipt", "actor": 1, "data": {"action": "give_food", "ok": true, "why": "started"}}
	var g_started_coin := {"id": 222, "tick": 92, "kind": "receipt", "actor": 1, "data": {"action": "give_coin", "to": 4, "ok": true, "why": "started"}}
	check(cue([g_started_food]).is_empty(), "started give_food receipt gave a cue")
	check(cue([g_started_coin]).is_empty(), "started give_coin receipt gave a cue")

	var hand_thing := {"id": 23, "tick": 93, "kind": "receipt", "actor": 1, "data": {"action": "hand", "to": 5, "ok": true, "why": "handed", "thing": 77}}
	r = cue([hand_thing], {77: "lantern"})
	check(r.size() == 1 and r[0]["tone"] == "good" and r[0]["text"] == "Handed Bo a lantern", "hand lantern: " + str(r))
	var hand_flower := {"id": 231, "tick": 93, "kind": "receipt", "actor": 1, "data": {"action": "hand", "to": 4, "ok": true, "why": "handed", "kind": "flower"}}
	r = cue([hand_flower])
	check(r.size() == 1 and r[0]["text"] == "Handed Ari a flower", "hand flower article: " + str(r))

	var agree := {"id": 24, "tick": 94, "kind": "receipt", "actor": 1, "data": {"action": "agree", "to": 4, "ok": true, "why": "said yes"}}
	r = cue([agree])
	check(r.size() == 1 and r[0]["tone"] == "good" and "Agreed" in r[0]["text"] and "Ari" in r[0]["text"], "agree: " + str(r))
	# when _settle_ask fails right after agree, report the failure instead of claiming "Agreed"
	var agree_failed := {"id": 241, "tick": 94, "kind": "receipt", "actor": 4, "parents": [100, 24],
			"data": {"action": "ask_food", "to": 1, "ok": false, "why": "nothing to spare"}}
	r = cue([agree, agree_failed])
	check(r.size() == 1 and r[0]["tone"] == "bad" and "nothing to spare" in r[0]["text"],
			"failed agree settlement claimed Agreed: " + str(r))

	var decline := {"id": 25, "tick": 95, "kind": "receipt", "actor": 1, "data": {"action": "decline", "to": 4, "ok": true, "why": "said no"}}
	r = cue([decline])
	check(r.size() == 1 and r[0]["tone"] == "muted" and "Declined" in r[0]["text"] and "Ari" in r[0]["text"], "decline: " + str(r))

	var settle_rcpt := {"id": 26, "tick": 90, "kind": "receipt", "actor": 1, "data": {"action": "settle", "to": 4, "ok": true, "why": "made good"}}
	r = cue([mended, settle_rcpt])
	check(r.size() == 1 and "Word made good" in r[0]["text"], "settle receipt wasn't deduped beside mended: " + str(r))
	r = cue([settle_rcpt])
	check(r.size() == 1 and r[0]["text"] == "Settled with Ari", "standalone settle: " + str(r))

	var no_coin := {"id": 27, "tick": 96, "kind": "receipt", "actor": 1, "data": {"action": "give_coin", "to": 4, "ok": false, "why": "no coin to give"}}
	r = cue([no_coin])
	check(r.size() == 1 and r[0]["tone"] == "bad" and "no coin to give" in r[0]["text"], "refused typed gift: " + str(r))

	var other_rcpt := {"id": 28, "tick": 96, "kind": "receipt", "actor": 4, "data": {"action": "give_coin", "to": 5, "ok": true, "why": "gave", "coin": 2}}
	check(cue([other_rcpt]).is_empty(), "unrelated gift gave a cue")

	# 4. Deals: bare promise skipped (contract handles it), food buy/give and offer gift shown.
	var bare_deal := {"id": 29, "tick": 97, "kind": "deal", "actor": 4, "data": {"move": "offer", "from": 1, "to": 4, "gives": {}, "gets": {}, "ok": true}}
	check(cue([bare_deal]).is_empty(), "bare promise deal gave a duplicate cue")
	var buy_deal := {"id": 30, "tick": 97, "kind": "deal", "actor": 4, "data": {"move": "wants_to_buy_food", "from": 4, "to": 1, "coin": 4, "ok": true}}
	r = cue([buy_deal])
	check(r.size() == 1 and "Bought 1 food from Ari" in r[0]["text"], "buy deal: " + str(r))
	var offer_gift := {"id": 31, "tick": 97, "kind": "deal", "actor": 4, "data": {"move": "offer", "from": 1, "to": 4, "gives": {"coin": 2}, "gets": {}, "ok": true}}
	r = cue([offer_gift])
	check(r.size() == 1 and r[0]["text"] == "Gave Ari 2 coin", "offer gift: " + str(r))

	var refused := {"kind": "receipt", "actor": 1, "data": {"action": "offer", "to": 4, "ok": false, "why": "no use for it"}}
	check(ConvoStage.ledger_receipts([refused], 1, 4) == [refused], "show failed offer in conversation")
	check("no use for it" in LedgerCue.convo_receipt_line(refused, 1, NAMES), "show the offer failure reason")
	check(ConvoStage.ledger_receipts([refused], 1, 5).is_empty(), "offer leaked into another conversation")
	refused.data.ok = true
	check(ConvoStage.ledger_receipts([refused], 1, 4).is_empty(), "successful offer already has a deal line")

	# 5. ConvoStage.ledger_receipts keeps give/yes-no receipts in thread and skips started + duplicate settle.
	var conv_evs := [mended, settle_rcpt, g_started_coin, g_coin, agree, no_coin, other_rcpt]
	var kept_rcpts := ConvoStage.ledger_receipts(conv_evs, 1, 4)
	check(kept_rcpts.map(func(e): return int(e["id"])) == [21, 24, 27],
			"convo ledger_receipts: " + str(kept_rcpts.map(func(e): return int(e["id"]))))
	check(LedgerCue.convo_receipt_line(g_coin, 1, NAMES) == "Gave Ari 2 coin", "convo receipt line")
	check(LedgerCue.convo_receipt_line(g_started_coin, 1, NAMES) == "", "started receipt leaked into convo")

	# 6. Layout & fade: never collides with bottom dock, portrait popup, HUD or active unprompted whisper.
	var view := Vector2(1280, 720)
	var hints := Rect2(12, 678, 360, 32)
	var dock := Rect2(124, 490, 1032, 204)
	var p_closed := LedgerCue.cue_pos(view, hints, Rect2(), 110.0, false)
	var p_closed_up := LedgerCue.cue_pos(view, hints, Rect2(), 110.0, true)
	check(p_closed["pos"].y < hints.position.y and p_closed_up["pos"].y < p_closed["pos"].y,
			"closed cue pos didn't clear hints/unprompted: %s %s" % [p_closed, p_closed_up])
	var p_open := LedgerCue.cue_pos(view, Rect2(), dock, 110.0, false)
	var p_open_up := LedgerCue.cue_pos(view, Rect2(), dock, 110.0, true)
	check(p_open["pos"].y <= dock.position.y - 50.0 and p_open_up["pos"].y < p_open["pos"].y,
			"open dock cue didn't clear portrait/unprompted: %s %s" % [p_open, p_open_up])
	var deal_dock := Rect2(60.8, 151.0, 518.4, 303.0)
	var p_tight := LedgerCue.cue_pos(Vector2(640, 480), Rect2(), deal_dock, 110.0, false)
	check(p_tight["pos"].x > 183.0 and p_tight["pos"].y < deal_dock.position.y - 8.0,
			"tight deal dock cue collided with portrait/dock: %s" % [p_tight])
	check(LedgerCue.alpha_at(-0.1) == 0.0 and LedgerCue.alpha_at(0.5) > 0.9
			and LedgerCue.alpha_at(LedgerCue.LIFE_S) == 0.0, "fade curve broken")
	check(LedgerCue.sound_for([missed], 1) == "promise" and LedgerCue.sound_for([no_coin], 1) == "broken"
			and LedgerCue.sound_for([agree], 1) == "click" and LedgerCue.sound_for([hand_flower], 1) == "click"
			and LedgerCue.sound_for([g_started_food], 1) == "", "ledger cue sound_for")

	# 7. Every produced cue is short and drawable by the fallback font.
	for x in seen:
		check(str(x["text"]) != "" and str(x["text"]).length() <= LedgerCue.MAX_LEN, "cue length: " + str(x))
		check(drawable(str(x["text"])), "undrawable glyph in cue: " + str(x))

	if bad.is_empty():
		print("ledger cue: ok (%d cues; contracts, missed, kept, mended, breach, deals, receipts, layout)" % seen.size())
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func drawable(s: String) -> bool:
	for i in s.length():
		if s.unicode_at(i) > 127 and not FONT_HAS.contains(s[i]):
			return false
	return true
