# Headless, no server:  godot --headless --path client/godot --script res://tests/test_intro_arc.gd
# Opening exposition & warming-up first-quest rules (intro_arc.gd + session_arc.gd intro card):
# - gating matches onboard_card (on in browser clean view; off on desktop unless --brief 1 or --intro 1;
#   always off for --intro 0, --brief 0, --panels 1, and every screenshot/dev flag)
# - exposition is grounded strictly in what this body knows (name, role, article, place, household, nearby awake,
#   holdings), never leaks #id tags, uses only font-drawable characters, and adapts to real stakes vs quiet arrival
#   and to words-only / typed-acts worlds
# - first-quest act recognition accepts completed ledger acts (deal, contract, kept, mended, made, sell_good,
#   produce, completed give/buy/hand/settle receipts) and rejects "started", "had enough", refused receipts, and chat
# - session_arc intro panel shows, refreshes in place, dismisses cleanly, and keeps every button FOCUS_NONE
extends SceneTree

const IntroArc := preload("res://scripts/intro_arc.gd")
const Arc := preload("res://scripts/session_arc.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Story := preload("res://scripts/story_thread.gd")

const DAY := 144
const FONT_HAS := "·…—–“”−’›×•"

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func drawable(s: String) -> bool:
	for i in s.length():
		if s.unicode_at(i) > 127 and not FONT_HAS.contains(s[i]):
			return false
	return true


func check_expo_drawable(e: Dictionary, tag: String) -> void:
	for k in ["title", "subtitle", "premise", "hook_label", "hook_line", "controls", "button"]:
		var s := str(e.get(k, ""))
		check(s != "" and drawable(s), "%s: bad %s: %s" % [tag, k, s])
		check(not s.contains("(#"), "%s: leaked #id in %s: %s" % [tag, k, s])
	for line in e.get("body_lines", []):
		var ls := str(line)
		check(ls != "" and ls.length() <= IntroArc.MAX_LINE and drawable(ls), "%s: bad body line: %s" % [tag, ls])
		check(not ls.contains("(#"), "%s: leaked #id in body: %s" % [tag, ls])
	for step in e.get("quest_steps", []):
		var ss := str(step)
		check(ss != "" and ss.length() <= IntroArc.MAX_LINE and drawable(ss), "%s: bad quest step: %s" % [tag, ss])


func _init() -> void:
	# 1. Enable gating: web default on, desktop default off, explicit flags win, dev/screenshot flags always off.
	check(IntroArc.enabled({"inhabit": "3"}, true, true), "web clean view: off by default")
	check(not IntroArc.enabled({"inhabit": "3"}, false, true), "desktop clean view: on by default")
	check(IntroArc.enabled({"inhabit": "3", "brief": "1"}, false, true), "desktop --brief 1: off")
	check(IntroArc.enabled({"inhabit": "3", "intro": "1"}, false, true), "desktop --intro 1: off")
	check(not IntroArc.enabled({"inhabit": "3", "intro": "0"}, true, true), "web --intro 0: on")
	check(not IntroArc.enabled({"inhabit": "3", "brief": "0"}, true, true), "web --brief 0: on")
	check(IntroArc.enabled({"inhabit": "3", "brief": "0", "intro": "1"}, false, true), "explicit --intro 1 didn't override --brief 0")
	check(not IntroArc.enabled({"inhabit": "3", "intro": "1"}, true, false), "panels mode: on")
	for k in Card.OFF + IntroArc.EXTRA_OFF:
		check(not IntroArc.enabled({"inhabit": "3", k: "1"}, true, true), "web with --%s: on" % k)
		check(not IntroArc.enabled({"inhabit": "3", k: "1", "intro": "1"}, false, true), "--intro 1 with --%s: on" % k)

	# 2. Quiet-morning exposition: grounded body facts + 3-beat warm-up quest.
	var me := {"id": 1, "name": "Mimi Sasa", "role": "farmer", "family": 2, "home": "house_3"}
	var fam := [{"id": 1, "name": "Mimi Sasa"}, {"id": 2, "name": "Kiri Sasa"}, {"id": 3, "name": "Oti Sasa"}]
	var v := {
		"tick": 48, "place": "plaza", "asleep": false, "food": 3, "coin": 12, "food_price": 4,
		"present": [{"id": 4, "name": "Ari Kaor"}, {"id": 5, "name": "Bo Lumi", "asleep": true}],
	}
	var quiet_th := Story.active_thread(me, v, [], {1: "Mimi Sasa", 4: "Ari Kaor"}, DAY, {})
	var e_quiet := IntroArc.exposition(me, fam, v, DAY, quiet_th, false, false, false)
	check(e_quiet["title"] == "AORANGI" and e_quiet["subtitle"] == "Day 1 · Morning", "quiet header: " + str(e_quiet["subtitle"]))
	check("words propose" in str(e_quiet["premise"]).to_lower(), "premise missing core rule")
	check(e_quiet["body_lines"][0] == "You wake as Mimi Sasa, a farmer, at the plaza.", "wake line: " + str(e_quiet["body_lines"][0]))
	check("Kiri and Oti" in str(e_quiet["body_lines"][1]) and "Ari is awake nearby." in str(e_quiet["body_lines"][1]),
			"household + nearby: " + str(e_quiet["body_lines"][1]))
	check(e_quiet["body_lines"][2] == "You carry 3 food and 12 coin. Food is 4 coin at the market.",
			"holdings line: " + str(e_quiet["body_lines"][2]))
	check(e_quiet["hook_label"] == "First morning", "quiet hook label: " + str(e_quiet["hook_label"]))
	check(e_quiet["quest_steps"].size() == 3 and e_quiet["quest_steps"][0] == "Greet Ari nearby",
			"quiet quest steps: " + str(e_quiet["quest_steps"]))
	check(e_quiet["button"] == "Step into Aorangi", "button text: " + str(e_quiet["button"]))
	check_expo_drawable(e_quiet, "quiet")

	# 3. Vowel role article, alone, asleep, words-only + typed acts, real ledger stake preemption.
	var artisan := {"id": 1, "name": "Tama Reo", "role": "artisan", "family": -1, "home": "house_1"}
	var v_asleep := {"tick": DAY + 90, "place": "house_1", "asleep": true, "food": 2, "coin": 5, "present": []}
	var e_asleep := IntroArc.exposition(artisan, [], v_asleep, DAY, {}, true, true, true)
	check(e_asleep["subtitle"] == "Day 2 · Afternoon", "afternoon subtitle: " + str(e_asleep["subtitle"]))
	check(e_asleep["body_lines"][0] == "You wake as Tama Reo, an artisan, asleep at your home.",
			"vowel article + asleep: " + str(e_asleep["body_lines"][0]))
	check("You keep your own hearth." in str(e_asleep["body_lines"][1]), "alone line: " + str(e_asleep["body_lines"][1]))
	check("wake on your own" in str(e_asleep["controls"]), "asleep controls: " + str(e_asleep["controls"]))
	check(e_asleep["quest_steps"][0] == "Greet a neighbour in the plaza", "nobody nearby step: " + str(e_asleep["quest_steps"][0]))
	check("gift or promise" in str(e_asleep["quest_steps"][1]), "words-only typed hands step: " + str(e_asleep["quest_steps"][1]))
	check_expo_drawable(e_asleep, "asleep")

	var e_wo := IntroArc.exposition(me, fam, v, DAY, quiet_th, true, true, true)
	check("yes, no, or a gift" in str(e_wo["controls"]), "words-only typed controls: " + str(e_wo["controls"]))
	check_expo_drawable(e_wo, "words_only")

	var stake_th := {"id": "owed:4", "kind": "debt_owed", "headline": "Ari (#4) owes you 2 food by noon",
			"beat": 1, "beat_text": "Find Ari (#4) at the market", "done": false}
	var e_stake := IntroArc.exposition(me, fam, v, DAY, stake_th, false, true, true)
	check(e_stake["hook_label"] == "Already in motion", "real stake label: " + str(e_stake["hook_label"]))
	check(e_stake["hook_line"] == "Ari owes you 2 food by noon — Find Ari at the market.",
			"real stake line (stripped #id): " + str(e_stake["hook_line"]))
	check(e_stake["quest_steps"].is_empty(), "real stake should not show tutorial steps")
	check_expo_drawable(e_stake, "real_stake")

	# 4. First-quest act classifier: accepts completed ledger acts, rejects started/refused/small-talk.
	check(IntroArc.is_first_quest_act({"kind": "deal", "actor": 4, "data": {"from": 4, "to": 1, "ok": true}}, 1), "deal ok")
	check(not IntroArc.is_first_quest_act({"kind": "deal", "actor": 4, "data": {"from": 4, "to": 1, "ok": false}}, 1), "deal refused")
	check(IntroArc.is_first_quest_act({"kind": "contract", "actor": 4, "data": {"parties": [4, 1]}}, 1), "contract party")
	check(not IntroArc.is_first_quest_act({"kind": "contract", "actor": 4, "data": {"parties": [4, 5]}}, 1), "other contract")
	check(IntroArc.is_first_quest_act({"kind": "kept", "actor": 1, "data": {}}, 1), "kept by me")
	check(IntroArc.is_first_quest_act({"kind": "mended", "actor": 1, "data": {}}, 1), "mended by me")
	check(IntroArc.is_first_quest_act({"kind": "made", "actor": 1, "data": {"goods": {"wood": 1}}}, 1), "made by me")
	check(IntroArc.is_first_quest_act({"kind": "sell_good", "actor": 1, "data": {"goods": {"wood": 1}, "coin": 3}}, 1), "sell_good by me")
	check(IntroArc.is_first_quest_act({"kind": "produce", "actor": 1, "data": {"food": 1}}, 1), "produce by me")
	for why in IntroArc.COMPLETED_RECEIPT_WHY:
		check(IntroArc.is_first_quest_act({"kind": "receipt", "actor": 1, "data": {"action": "give_food", "ok": true, "why": why}}, 1),
				"receipt why=%s" % why)
	check(not IntroArc.is_first_quest_act({"kind": "receipt", "actor": 1, "data": {"action": "give_food", "ok": true, "why": "started"}}, 1),
			"started receipt must not complete quest")
	check(not IntroArc.is_first_quest_act({"kind": "receipt", "actor": 1, "data": {"action": "buy_food", "ok": true, "why": "had enough"}}, 1),
			"had enough receipt must not complete quest")
	check(not IntroArc.is_first_quest_act({"kind": "receipt", "actor": 1, "data": {"action": "give_food", "ok": false, "why": "gave"}}, 1),
			"failed receipt must not complete quest")
	check(not IntroArc.is_first_quest_act({"kind": "said", "actor": 1, "data": {"with": 4, "text": "Hi"}}, 1),
			"small talk must not complete quest")

	# 5. SessionArc intro panel lifecycle + focus safety.
	var arc = Arc.new()
	arc.build()
	root.add_child(arc)
	check(not arc.intro_open(), "intro shouldn't open by itself")
	arc.show_intro(e_quiet)
	check(arc.intro_open(), "show_intro didn't open")
	arc.show_intro(e_stake, true)  # quiet refresh in place
	check(arc.intro_open(), "quiet refresh closed intro")
	var buttons: Array = arc.find_children("*", "BaseButton", true, false)
	check(buttons.size() >= 7 and buttons.all(func(b): return b.focus_mode == Control.FOCUS_NONE),
			"an intro or menu button takes keyboard focus")
	check(arc.dismiss_intro() and not arc.intro_open(), "dismiss_intro didn't close")
	check(not arc.dismiss_intro(), "second dismiss_intro returned true")
	arc.free()

	if bad.is_empty():
		print("intro arc: ok (gating, body-grounded exposition, real-stake preemption, quest acts, focus-safe panel)")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
