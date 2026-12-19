# Headless, no server:  godot --headless --path client/godot --script res://tests/test_ledger_cue.gd
# P2 words-only ledger cues (ledger_cue.gd, convo_stage.gd): quiet confirmations when a line or act creates,
# updates or settles a promise or gift (contract, missed, kept, mended, breach, deal, and give/yes-no/settle
# receipts — including Engine 98 typed-act receipts — and the village chest's tithe and alms), and never for a line
# that held nothing (unheld, Wave E C-E1). Pure functions over events and viewport rects.
extends SceneTree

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


func _init() -> void:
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

	var c_other := {"id": 13, "tick": 30, "kind": "contract", "actor": 4, "data": {"parties": [4, 5], "clauses": [
		{"by": 4, "to": 5, "kind": "hand", "what": {"food": 1}, "due": 72, "state": "open"}]}}
	check(cue([c_other]).is_empty(), "bystander contract gave a cue")

	# 2. Updated (missed), settled (kept, mended), and broken (breach).
	var missed := {"id": 14, "tick": 72, "kind": "missed", "actor": 1, "data": {"contract": 10, "clause": 0, "to": 4, "due": 108}}
	r = cue([missed])
	check(r.size() == 1 and r[0]["tone"] == "promise" and "Ari" in r[0]["text"] and "dusk" in r[0]["text"],
			"missed: " + str(r))
	# E156-now (Wave D blueprint §2.2): you waited at the place with the goods and they didn't come: owed, not moved.
	# The body held or too sick, or their miss naming you (its `why` never reaches you), is a promise moved
	var alone := {"id": 20, "tick": 115, "kind": "missed", "actor": 1, "data": {"contract": 10, "clause": 0, "to": 4, "due": null, "why": "alone"}}
	r = cue([alone])
	check(r.size() == 1 and r[0]["tone"] == "promise" and r[0]["who"] == 4 and r[0]["text"] == "Waited for Ari · owed when you next meet",
			"missed alone: " + str(r))
	var held := {"id": 21, "tick": 108, "kind": "missed", "actor": 1, "data": {"contract": 10, "clause": 0, "to": 4, "due": 252, "why": "held"}}
	var theirs := {"id": 22, "tick": 115, "kind": "missed", "actor": 4, "data": {"contract": 11, "clause": 0, "to": 1, "due": null}}
	var their_alone := {"id": 23, "tick": 115, "kind": "missed", "actor": 4, "data": {"contract": 11, "clause": 0, "to": 1, "due": null, "why": "alone"}}
	r = cue([held]) + cue([theirs]) + cue([their_alone])
	check(r.map(func(x): return [x["tone"], x["text"]]) == [["promise", "Promise with Ari moved · by dusk tomorrow"],
			["promise", "Promise with Ari moved · when you next meet"], ["promise", "Promise with Ari moved · when you next meet"]],
			"missed held, and theirs: " + str(r))
	check(LedgerCue.sound_for([alone], 1) == "promise", "missed alone sound")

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
	check(r.size() == 1 and r[0]["text"] == "Bought 1 food from Ari · 4 coin", "legacy buy deal: " + str(r))
	buy_deal["data"]["food"] = 2
	r = cue([buy_deal])
	check(r.size() == 1 and r[0]["text"] == "Bought 2 food from Ari · 4 coin", "buy deal: " + str(r))
	check("You bought 2 food from Ari Kaor for 4 coin." in ConvoStage.thread_line(buy_deal, {"id": 1}, NAMES), "buy in conversation")
	var sale := {"kind": "deal", "actor": 1, "data": {"move": "wants_to_buy_food", "from": 1, "to": 4, "food": 2, "coin": 4, "ok": true}}
	r = cue([sale])
	check(r.size() == 1 and r[0]["text"] == "Sold 2 food to Ari · 4 coin", "sale: " + str(r))
	check("You sold 2 food to Ari Kaor for 4 coin." in ConvoStage.thread_line(sale, {"id": 1}, NAMES), "sale in conversation")
	var gift := {"kind": "deal", "actor": 4, "data": {"move": "asks_food", "from": 4, "to": 1, "ok": true}}
	r = cue([gift])
	check(r.size() == 1 and r[0]["text"] == "Ari gave you 1 food", "legacy gift: " + str(r))
	gift["data"]["food"] = 2
	r = cue([gift])
	check(r.size() == 1 and r[0]["text"] == "Ari gave you 2 food", "incoming gift: " + str(r))
	var given := {"kind": "deal", "actor": 1, "data": {"move": "asks_food", "from": 1, "to": 4, "food": 3, "ok": true}}
	r = cue([given])
	check(r.size() == 1 and r[0]["text"] == "Gave Ari 3 food", "outgoing gift: " + str(r))
	var offer_gift := {"id": 31, "tick": 97, "kind": "deal", "actor": 4, "data": {"move": "offer", "from": 1, "to": 4, "gives": {"coin": 2}, "gets": {}, "ok": true}}
	r = cue([offer_gift])
	check(r.size() == 1 and r[0]["text"] == "Gave Ari 2 coin", "offer gift: " + str(r))

	# 4b. The village chest's own (Aorangi Wave B, 03 §2.2; sim_economy): the midnight tithe your purse paid in, neutral,
	# and the alms the chest paid toward your food, good; someone else's, or one of nothing, says nothing.
	var tithe := {"id": 40, "tick": DAY, "kind": "tithe", "origin": "rule", "actor": 1, "data": {"coin": 7.0}, "parents": []}
	r = cue([tithe])
	check(r.size() == 1 and r[0]["text"] == "Paid 7 coin to the village chest" and r[0]["tone"] == "muted" and int(r[0]["who"]) == -1,
			"tithe: " + str(r))
	var alms := {"id": 41, "tick": DAY + 50, "kind": "alms", "origin": "rule", "actor": 1, "data": {"coin": 2, "chest": 40}, "parents": [39]}
	r = cue([alms])
	check(r.size() == 1 and r[0]["text"] == "The chest paid 2 coin toward your food" and r[0]["tone"] == "good" and int(r[0]["who"]) == -1,
			"alms: " + str(r))
	check(cue([tithe, alms]).map(func(x): return x["tone"]) == ["muted", "good"], "a tithe and alms in one batch")
	check(cue([{"id": 42, "tick": DAY, "kind": "tithe", "actor": 4, "data": {"coin": 5}}]).is_empty()
			and cue([{"id": 43, "tick": DAY + 50, "kind": "alms", "actor": 5, "data": {"coin": 1, "chest": 30}}]).is_empty(),
			"someone else's tithe or alms gave a cue")
	check(cue([{"id": 44, "tick": DAY, "kind": "tithe", "actor": 1, "data": {"coin": 0}}]).is_empty()
			and cue([{"id": 45, "tick": DAY, "kind": "tithe", "actor": 1, "data": {}}]).is_empty()
			and cue([{"id": 46, "tick": DAY, "kind": "alms", "actor": 1, "data": {"coin": "2"}}]).is_empty(), "a tithe or alms of nothing gave a cue")
	check(LedgerCue.sound_for([tithe, alms], 1) == "", "the chest's cues rang a sound of their own (the purse's change sounds it)")

	# 4c. Wave E C-E1: a line of yours that held nothing (`unheld {to, why, line}`, the body's own, sent since Engine 156)
	# is honesty, not a debt or a breach: never a cue or a pill, never a sound, never a ledger line on the stage, for
	# every reason (each key of sim_twoway.UNHELD_SAY, "released", and one this client doesn't know yet).
	for why in ["", "unsure", "terms", "shape", "mixed", "request", "busy", "duplicate", "repayment", "goods", "place", "day",
			"past", "late", "asleep", "away", "count", "bring", "released", "a_future_reason"]:
		var u := {"id": 50, "tick": 60, "kind": "unheld", "origin": "rule", "actor": 1, "data": {"to": 4, "why": why, "line": 49},
				"parents": [49, 48]}
		check(cue([u]).is_empty() and LedgerCue.from_event(u, 1, NAMES).is_empty(), "unheld %s gave a ledger cue" % why)
		check(LedgerCue.sound_for([u], 1) == "", "unheld %s rang a ledger sound" % why)
		check(LedgerCue.convo_receipt_line(u, 1, NAMES) == "" and ConvoStage.ledger_receipts([u], 1, 4).is_empty(),
				"unheld %s became a ledger line on the stage" % why)
	var u_busy := {"id": 51, "tick": 60, "kind": "unheld", "origin": "rule", "actor": 1, "data": {"to": 4, "why": "busy", "line": 49},
			"parents": [49, 48]}
	r = cue([c_owe, u_busy])
	check(r.size() == 1 and r[0]["tone"] == "promise" and "you owe Ari 3 coin" in r[0]["text"], "an unheld beside a contract changed its cue: " + str(r))
	r = cue([u_busy, g_coin])
	check(r.size() == 1 and r[0]["text"] == "Gave Ari 2 coin", "an unheld beside a gift changed its cue: " + str(r))
	check(LedgerCue.sound_for([u_busy, missed], 1) == "promise" and LedgerCue.sound_for([u_busy, agree], 1) == "click",
			"an unheld hid a ledger sound beside it")
	check(ConvoStage.ledger_receipts([u_busy, g_coin, agree], 1, 4).map(func(e): return int(e["id"])) == [21, 24],
			"an unheld among the stage's ledger lines")
	check(cue([{"id": 52, "tick": 60, "kind": "unheld", "actor": 4, "data": {"to": 1, "why": "busy", "line": 47}}]).is_empty()
			and cue([{"id": 53, "tick": 60, "kind": "unheld", "actor": 1, "data": null}]).is_empty(), "an unheld naming you, or with no data, gave a cue")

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
		print("ledger cue: ok (%d cues; contracts, missed, kept, mended, breach, deals, receipts, the tithe and alms, no unheld, layout)" % seen.size())
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func drawable(s: String) -> bool:
	for i in s.length():
		if s.unicode_at(i) > 127 and not FONT_HAS.contains(s[i]):
			return false
	return true
