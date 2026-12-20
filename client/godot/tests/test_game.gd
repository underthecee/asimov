# Headless, no server:  godot --headless --path client/godot --script res://tests/test_game.gd
# The clean view's rules (game_rules.gd; joon 2026-12-07): a typed line goes to whoever stands nearest among those
# who can hear, unless it speaks to someone by name; the chat takes the lines worth reading. Nothing is listed to
# pick (2026-12-19): talk is typed, and the world is clicked, so the keys' plate names no E.
extends SceneTree

const Game := preload("res://scripts/game_rules.gd")
const Look := preload("res://scripts/game_look.gd")
const OnboardCard := preload("res://scripts/onboard_card.gd")
const Keys := preload("res://scripts/walk_keys.gd")
const MapView := preload("res://scripts/map_view.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")
const LiveClient := preload("res://scripts/live_client.gd")
const Inhabitant := preload("res://scripts/ctl_inhabitant.gd")
const Words := preload("res://scripts/inhabit_ui.gd")

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	var names := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi", 6: "Cal Vota", 7: "Ari Deka", 9: "Dena Roelmi"}
	# who stands nearest: by tiles, ties to the lower id, and the last pick stays unless someone is clearly nearer
	var spots := {4: Vector2(3, 0), 5: Vector2(0, 2), 6: Vector2(0, -2)}
	check(Game.nearest(spots, Vector2.ZERO) == 5, "nearest isn't the nearer of two at one distance by id: %d" % Game.nearest(spots, Vector2.ZERO))
	check(Game.nearest(spots, Vector2.ZERO, 6) == 6, "the listener swapped with someone no nearer")
	check(Game.nearest(spots, Vector2.ZERO, 4) == 4, "the listener swapped for someone a tile nearer")
	check(Game.nearest(spots, Vector2(-2, 2), 4) == 5, "the listener stayed with someone much further off")
	check(Game.nearest(spots, Vector2.ZERO, 8) == 5, "a listener who left was kept")
	check(Game.nearest({}, Vector2.ZERO, 4) == -1, "nobody there, and someone was picked")

	# whom a line is for
	var hear := [4, 5, 6]
	var a := Game.aim("Good morning.", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 5, "a plain line didn't go to the nearest: %s" % [a])
	a = Game.aim("Cal, do you have a moment?", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 6, "a line that names a hearer didn't go to them: %s" % [a])
	a = Game.aim("hey cal! over here", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 6, "a greeting and a name in small letters didn't reach them: %s" % [a])
	a = Game.aim("Is that you, Bo?", hear, [], names, 1, 4, -1)
	check(a["how"] == "say" and a["to"] == 5, "a name closing the line didn't reach them: %s" % [a])
	# two share a first name: the one who can hear is meant
	a = Game.aim("Ari, a word?", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 4, "of two of one name, the one out of earshot was picked: %s" % [a])
	# talk about someone is not talk to them: gossip goes to the nearest, though the one named stands by
	a = Game.aim("Cal stole my bread yesterday.", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 5, "a line about someone went to them: %s" % [a])
	a = Game.aim("Tell Cal to come find me", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 5, "a message for someone went to them: %s" % [a])
	# named, and out of earshot: nobody else gets the line (62's and 67's AI playtests: lines to the wrong villager)
	a = Game.aim("Dena, are you there?", hear, [], names, 1, 5, -1)
	check(a["how"] == "" and "Dena Roelmi isn't close enough" in a["why"], "a line to someone out of earshot went on: %s" % [a])
	# named, walking by in sight: called out to
	a = Game.aim("Dena, wait!", hear, [9], names, 1, 5, 9)
	check(a["how"] == "hail" and a["to"] == 9, "someone walking by wasn't called to by name: %s" % [a])
	# nobody can hear: the nearest passer is called to, else nobody
	a = Game.aim("Hello there", [], [9], names, 1, -1, 9)
	check(a["how"] == "hail" and a["to"] == 9, "with nobody in earshot the passer wasn't called to: %s" % [a])
	a = Game.aim("Hello there", [], [], names, 1, -1, -1)
	check(a["how"] == "" and a["why"] == "Nobody is close enough to hear you.", "a line to nobody: %s" % [a])
	# your own name names nobody
	a = Game.aim("Mimi, that's me.", hear, [], names, 1, 5, -1)
	check(a["how"] == "say" and a["to"] == 5, "the player's own name took the line: %s" % [a])
	# two in earshot share a first name (review of #163): the line goes to the nearer, the one ringed, whatever
	# their ids; a full name still picks its one; with neither the nearest of all, the nearer of the two
	var twins := {1: "Mimi Sasa", 14: "Riri Vota", 40: "Bo Deka", 89: "Riri Roelmi"}
	var at := {14: Vector2(10, 0), 40: Vector2(3, 0), 89: Vector2(1, 0)}
	a = Game.aim("Riri, could you spare some food?", [14, 40, 89], [], twins, 1, 89, -1, at, Vector2.ZERO)
	check(a["how"] == "say" and a["to"] == 89, "a shared first name didn't go to the nearest one: %s" % [a])
	a = Game.aim("Riri Vota, a word?", [14, 40, 89], [], twins, 1, 89, -1, at, Vector2.ZERO)
	check(a["to"] == 14, "a full name didn't pick its one: %s" % [a])
	at[89] = Vector2(6, 0)
	a = Game.aim("Riri, a word?", [14, 40, 89], [], twins, 1, 40, -1, at, Vector2.ZERO)
	check(a["to"] == 89, "of two named, neither the nearest of all, the farther one got the line: %s" % [a])
	a = Game.aim("Riri, wait!", [40], [14, 89], twins, 1, 40, 14, at, Vector2.ZERO)
	check(a["how"] == "hail" and a["to"] == 14, "of two named passers the one already nearest wasn't called: %s" % [a])
	check(Game.aim_label({"how": "say", "to": 6}, names) == "To Cal Vota:", "the chat line doesn't say whom it is for")
	check(Game.aim_label({"how": "hail", "to": 9}, names) == "Call out to Dena Roelmi:", "the chat line doesn't say it calls out")
	check(Game.aim_label({"how": "", "to": -1}, names) == "Nobody hears:", "the chat line doesn't say nobody hears")

	# what the chat shows
	var ev := func(kind: String, actor: int, data: Dictionary) -> Dictionary: return {"kind": kind, "actor": actor, "data": data}
	for k in ["said", "reply", "voiced", "deal", "contract", "kept", "breach", "came", "handback", "halt"]:
		check(Game.in_chat(ev.call(k, 4, {}), 1), "%s isn't in the chat" % k)
	for k in ["wake", "arrive", "eat", "talk", "sell", "sleep", "moved", "meet", "plan_receipt"]:
		check(not Game.in_chat(ev.call(k, 4, {}), 1), "%s is in the chat" % k)
	check(not Game.in_chat(ev.call("activity", 4, {"activity": "work"}), 1), "someone going to work is in the chat")
	check(not Game.in_chat(ev.call("activity", 1, {"activity": "work"}), 1), "your own walk to work is in the chat")
	check(Game.in_chat(ev.call("activity", 1, {"activity": "home", "bedtime": true}), 1), "bedtime taking your body isn't said")
	check(Game.in_chat(ev.call("activity", 1, {"activity": "work", "idle": true}), 1), "your body going on with its day isn't said")
	check(Game.in_chat(ev.call("receipt", 1, {"action": "say", "ok": false, "why": "target asleep"}), 1), "a line that failed isn't said")
	check(not Game.in_chat(ev.call("receipt", 1, {"action": "say", "ok": true, "why": "said"}), 1), "a line that went through is said twice")
	check(Game.in_chat(ev.call("receipt", 4, {"action": "give_food", "ok": true, "why": "gave", "to": 1}), 1), "a gift to you isn't said")

	# your own lines and what names you are always in the chat; other people's talk only from close by
	check(Game.yours(ev.call("said", 1, {"with": 4}), 1) and Game.yours(ev.call("reply", 4, {"with": 1}), 1)
			and Game.yours(ev.call("contract", 4, {"parties": [4, 1]}), 1) and Game.yours(ev.call("deal", 4, {"from": 4, "to": 1.0}), 1),
			"an event of yours isn't yours")
	check(Game.yours({"kind": "fire", "actor": null, "data": {"family": 3}}, 1), "a fire isn't everyone's")
	check(not Game.yours(ev.call("voiced", 4, {"to": 5}), 1) and not Game.yours(ev.call("moved", 4, {"to": [1, 2]}), 1),
			"someone else's talk is yours")
	var talk := [{"who": 4, "to": 5, "text": "Hello."}, {"who": 5, "to": 4, "text": "Not bad."}]
	check(Game.overheard(talk, {4: Vector2(3, 0), 5: Vector2(9, 0)}, Vector2.ZERO, 1), "talk three tiles off isn't overheard")
	check(not Game.overheard(talk, {4: Vector2(8, 0), 5: Vector2(9, 0)}, Vector2.ZERO, 1), "talk across the plaza fills the chat")
	check(not Game.overheard(talk, {}, Vector2.ZERO, 1), "talk by people out of sight fills the chat")
	check(Game.overheard([{"who": 4, "to": 1.0, "text": "You there."}], {4: Vector2(9, 0)}, Vector2.ZERO, 1), "a line to you isn't in the chat")
	check(not Game.overheard([{"who": 4, "to": "self", "text": "Hm."}], {4: Vector2(9, 0)}, Vector2.ZERO, 1), "someone far off thinking aloud is in the chat")

	# the status line and the ask waiting on you
	var me := {"id": 1, "name": "Mimi Sasa", "home": "home3"}
	var st := Game.status({"tick": 60, "food": 2, "coin": 17, "hunger": 170, "asleep": false, "route": null}, me, 144)
	check(st == ["Mimi Sasa  ·  Day 1, 10:00", "2 food  ·  17 coin"], "the status line reads %s" % [st])
	st = Game.status({"tick": 60, "food": 0, "coin": 1, "hunger": 800, "asleep": true, "route": null,
			"carried": [{"id": 3, "kind": "flower"}]}, me, 144)
	check(st.size() == 3 and "holding" in st[1] and st[2] == "Asleep.", "the status line of a hungry sleeper reads %s" % [st])
	var ask := Game.ask_prompt({"asks": [{"from": 5, "name": "Bo Lumi", "action": "ask_food", "until": 70, "says": null},
			{"from": 4, "name": "Ari Kaor", "action": "ask_food", "until": 64, "says": "I've had nothing today."}]})
	check(ask.get("from") == 4 and "Ari Kaor asked you for food." in ask["text"] and "Y: give   N: not now" in ask["text"]
			and "nothing today" in ask["text"], "the ask waiting on you reads %s" % [ask])
	var trade_ask := Game.ask_prompt({"asks": [{"from": 6, "name": "Cor Deka", "action": "trade", "what": "cloth", "price": 3, "until": 65, "says": "Need cloth today."}]})
	check(trade_ask.get("from") == 6 and "Cor Deka wants to buy 1 cloth from you for 3 coin." in trade_ask["text"]
			and "Y: sell   N: not now" in trade_ask["text"], "trade ask prompt reads %s" % [trade_ask])
	check(Game.ask_prompt({"asks": []}).is_empty(), "an ask with nobody asking")
	check(ask.get("line") == "Ari Kaor asked you for food. “I've had nothing today.”", "the ask's own line reads %s" % [ask.get("line")])
	var parts := Game.status_parts({"tick": 60, "food": 0, "coin": 1, "hunger": 800, "asleep": false, "route": {"to": "market"},
			"carried": [{"id": 3, "kind": "flower"}]}, me, 144)
	check(parts["name"] == "Mimi Sasa" and parts["clock"] == "Day 1, 10:00" and is_equal_approx(parts["hour"], 10.0)
			and parts["food"] == 0 and parts["coin"] == 1 and parts["held"].begins_with("holding ") and parts["hunger"] != ""
			and parts["note"].begins_with("Walking to "), "the status plate's parts read %s" % [parts])
	check(Game.status_parts({"tick": 0, "food": 2, "coin": 3, "hunger": 100, "asleep": false, "route": null}, me, 144)["hunger"] == "",
			"a fed body is called hungry")

	# words over heads: yours and those to you are whole wherever they are said; other people's only from close by
	check(Game.bubble_whole(true, false, 99.0) and Game.bubble_whole(false, true, 99.0), "your own line or one to you is only a mark")
	check(Game.bubble_whole(false, false, Game.HEAR_TILES) and not Game.bubble_whole(false, false, Game.HEAR_TILES + 0.5),
			"other people's talk isn't whole within HEAR_TILES and a mark beyond")
	check(Game.NAME_TILES <= Game.HEAR_TILES and Game.BUBBLE_LINES < Game.BUBBLE_LINES_YOURS, "names or bubbles reach further than talk does")

	# the look (game_look.gd): words clear the surface they sit on, 4.5 to 1 at least and 7 to 1 for the body text
	# (Xbox Accessibility Guideline 102; WCAG's ratio), a plate taken at its worst, over white
	check(is_equal_approx(Look.contrast(Color.WHITE, Color.BLACK), 21.0) and is_equal_approx(Look.contrast(Color.RED, Color.RED), 1.0),
			"the contrast ratio is off")
	var plate := Look.plate_under(Color.WHITE)
	for c in [["words", Look.TEXT, 7.0], ["quiet words", Look.MUTED, 4.5], ["your colour", Look.YOU, 4.5], ["the warm colour", Look.WARM, 4.5],
			["the good colour", Look.GOOD, 4.5], ["the bad colour", Look.BAD, 4.5]]:
		check(Look.contrast(c[1], plate) >= c[2], "%s on a plate: %.1f to 1, under %.1f" % [c[0], Look.contrast(c[1], plate), c[2]])
	for paper in [Look.PAPER, Look.PAPER_WARM, Look.PAPER_YOU]:
		check(Look.contrast(Look.PAPER_INK, paper) >= 7.0, "a bubble's words: %.1f to 1" % Look.contrast(Look.PAPER_INK, paper))
		check(Look.contrast(Look.PAPER_NAME, paper) >= 4.5, "a bubble's speaker name: %.1f to 1" % Look.contrast(Look.PAPER_NAME, paper))
	check(Look.contrast(Look.KEY_INK, Look.KEY) >= 7.0, "a keycap's letter: %.1f to 1" % Look.contrast(Look.KEY_INK, Look.KEY))
	# ... and so does every line that reaches the chat, in whatever colour the feed wrote it (Review of #164: the
	# feed's red and grey were 3.8 to 1 on a plate). Every colour the client's scripts write is tried, and a new one.
	var tag := RegEx.create_from_string("color=(#[0-9a-fA-F]{6})")
	var feed := {"#123456": true}
	for f in ["inhabit_ui", "ctl_inhabitant", "talk_box", "promise_list", "offer_box", "verb_words"]:
		for m in tag.search_all(FileAccess.get_file_as_string("res://scripts/%s.gd" % f)):
			feed[m.get_string(1)] = true
	check(feed.size() >= 5, "the feed's colours weren't found: %s" % [feed.keys()])
	for hex in feed:
		var shown := Look.chat_line("[color=%s]X is asleep and didn't hear you.[/color]" % hex)
		var got := tag.search(shown)
		check(got != null and "X is asleep and didn't hear you." in shown and Look.contrast(Color.html(got.get_string(1)), plate) >= 4.5,
				"a chat line that came in %s is shown as %s" % [hex, shown])
	check(Look.chat_line("[color=#e07070]no[/color]") == "[color=#%s]no[/color]" % Look.BAD.to_html(false)
			and Look.chat_line("plain [b]words[/b]") == "plain [b]words[/b]", "a chat line's colour isn't the kit's of the same meaning")
	check(Look.FS >= 15 and Look.FS_SMALL >= 13, "the clean view's text got smaller")
	check(is_equal_approx(Look.ease_back(0.0), 0.0) and is_equal_approx(Look.ease_back(1.0), 1.0) and Look.ease_back(0.7) > 1.0
			and is_equal_approx(Look.ease_out(1.0), 1.0), "the eases don't start at 0, end at 1 and overshoot on the way")

	# how far the map is lit: what a body sees in the open, and to the far corner of the place it stands in
	var places := {"plaza": {"rect": [-5, -5, 10, 10]}}
	check(is_equal_approx(Game.clear_tiles({"place": null}, places, Vector2.ZERO), Game.SEE + 0.5), "in the open the light isn't SEE tiles")
	check(Game.clear_tiles({"place": "plaza"}, places, Vector2(-5, -5)) > 12.0, "at a corner of the plaza its far corner is dim")
	check(Game.bubble_s("Hi.") == 5.0 and Game.bubble_s("x".repeat(140)) == 13.0, "a bubble's time doesn't follow its length")

	# the arrival card's words (onboard_card.gd; tests/test_onboard_card.gd has the rest; the clean view no longer draws
	# it, test_main_probe.gd): its own rule, never in a launch that saves a frame, and its lines start with who you are
	check(OnboardCard.enabled({"inhabit": "3"}, true, true) and not OnboardCard.enabled({"inhabit": "3"}, false, true)
			and not OnboardCard.enabled({"inhabit": "3", "screenshot": "x.png"}, true, true), "the arrival card shows where it shouldn't")
	var card := OnboardCard.lines({"id": 1, "name": "Mimi Sasa", "role": "farmer"}, [], {"tick": 0, "place": "market"}, [], names, 144)
	check(card[0][0] == "You are Mimi Sasa, a farmer." and card[-1][1] == Look.MUTED, "the arrival card's lines: %s" % [card])

	# the art's frozen looks and the hour's light (art.gd, world_fx.gd; tests/test_art.gd has the rest)
	var Art = load("res://scripts/art.gd")
	var WorldFX = load("res://scripts/world_fx.gd")
	var looks := {0: [1, 0, 4], 1: [0, 2, 1], 2: [3, 0, 3], 3: [2, 0, 0], 4: [1, 1, 2], 5: [0, 0, 4], 29: [0, 0, 1], 99: [2, 1, 0]}
	for id in looks:
		var lk: Dictionary = Art.look(id)
		check([lk["skin"], lk["style"], lk["hair"]] == looks[id], "look(%d) is %s, not %s" % [id, lk, looks[id]])
	check(Art.facing_of(Vector2.ZERO) == 0 and Art.facing_of(Vector2(-1, 0)) == 1 and Art.facing_of(Vector2(1, 0)) == 2
			and Art.facing_of(Vector2(0, -1)) == 3, "facing_of picks the wrong row")
	check((WorldFX.grade(10.0)["tint"] as Color).a == 0.0, "10:00 has a tint over the map")

	# Lane 4 slice C (tests/test_convo.gd, test_journal.gd, test_village_map.gd, test_pockets.gd, test_click_nav.gd
	# and test_session_arc.gd have the rest): the stage's promises are yours with them, the pockets keep out of the
	# lower right corner, a click walks x first, the map pins a meeting with its hour, the title is the start page's
	var ConvoStage = load("res://scripts/convo_stage.gd")
	var Pockets = load("res://scripts/pockets_bar.gd")
	var ClickNav = load("res://scripts/click_nav.gd")
	var VillageMap = load("res://scripts/village_map.gd")
	var Arc = load("res://scripts/session_arc.gd")
	check(ConvoStage.sub_book({1: [{"by": 4, "to": 1}], 2: [{"by": 5, "to": 1}]}, 4).keys() == [1], "the promises between you and Ari")
	for vp in [Vector2(1280, 800), Vector2(1024, 640), Vector2(800, 600)]:
		var pr: Rect2 = Pockets.layout_rect(vp)
		check(pr.position.y >= vp.y - 52 and pr.position.x >= 180 and not pr.intersects(Rect2(vp - Vector2(330, 290), Vector2(316, 230))),
				"the pockets strip at %s: %s" % [vp, pr])
	check(ClickNav.dir(Vector2i(0, 0), Vector2i(2, 3)) == Vector2i(1, 0) and ClickNav.dir(Vector2i(2, 0), Vector2i(2, 3)) == Vector2i(0, 1),
			"a click's walk isn't x first, then y")
	var pins: Array = VillageMap.meeting_pins({9: [{"by": 4, "to": 1, "kind": "come", "state": "open", "place": "plaza", "at": 108,
			"time": "dusk", "due": 143}]}, {"plaza": {"anchor": [1, 1], "rect": [0, 0, 3, 3]}}, 60)
	check(pins.size() == 1 and pins[0]["label"] == "Plaza · at dusk today", "the map's pin: %s" % [pins])
	check(Arc.GAME_TITLE == "AORANGI" and not Arc.beat_enabled({"inhabit": "3", "screenshot": "x.png"}, true), "the arrival beat")
	# economy-1 (tests/test_goods_ui.gd has the rest): the welcome's goods as a table, their words, the strip on a narrow screen
	var GoodsTable = load("res://scripts/goods_table.gd")
	var gt = GoodsTable.from_welcome({"world": {"goods": {"wood": {"price": 1}, "tools": {"price": 1}, "remedy": {"price": 2}}}})
	check(gt.order == ["wood", "tools", "remedy"] and GoodsTable.from_welcome({"world": {}}).is_empty(), "the goods table: %s" % [gt.order])
	check(GoodsTable.describe_event({"kind": "receipt", "actor": 1, "data": {"ok": false, "why": "none to sell", "target": 4}}, 1, names, gt)
			== "Ari Kaor had none to sell." and GoodsTable.format_goods({"tools": 1, "wool": 2}, gt, "+") == "+1 tools, +2 wool", "the goods' words")
	var nr: Rect2 = Pockets.layout_rect(Vector2(640, 360), 220.0, 555.0)
	check(nr.end.x <= 630.0 and nr.position.x >= 180.0 and nr.position.y >= 308.0, "the pockets strip runs off a narrow screen: %s" % nr)

	# Pass 2 (Lane 6): walking keeps a person's pace in a slow world, and the HUD is walnut with ivory keys
	check(Keys.live_speed(8, 0.1, 1.0) >= 5.0 and Keys.live_speed(40, 0.1) >= Game.WALK_TILES_S, "the keys crawl in a slow world: %.2f tiles a second"
			% Keys.live_speed(8, 0.1, 1.0))
	check(is_equal_approx(Keys.live_speed(8, 2.0), 12.0) and is_equal_approx(Keys.live_speed(8, 0.1, 0.0), 0.8), "live_speed past its pace: %s %s"
			% [Keys.live_speed(8, 2.0), Keys.live_speed(8, 0.1, 0.0)])
	check(is_equal_approx(Keys.speed(40, 0.05), 2.0) and Keys.PULL_SEND_S < Keys.SEND_S, "speed() changed, or the clean view sends no sooner")
	# stride-1 (engine 99): welcome.world.stride governs walk speed without outrunning the engine
	check(Keys.world_stride({}) == 0.0 and is_equal_approx(Keys.world_stride({"world": {"stride": 12}}), 12.0), "world_stride read")
	check(is_equal_approx(Keys.walk_speed(40, 0.1, 12.0, true, 7.0), 7.0)
			and is_equal_approx(Keys.walk_speed(40, 0.1, 5.0, true, 7.0), 5.0)
			and is_equal_approx(Keys.walk_speed(40, 0.1, 12.0, false, 7.0), 12.0)
			and is_equal_approx(Keys.walk_speed(40, 0.05, 0.0, false, 7.0), 2.0), "walk_speed stride vs legacy")
	# Lane 8: quick tap moves one crisp tile instead of snapping back; long walk settles on its tile; bounds clamped
	check(Keys.stop_tile(Vector2(2.2, 3.0), Vector2i(2, 3), Vector2i(1, 0), [-10, -10, 10, 10]) == Vector2i(3, 3), "quick tap snapped back")
	check(Keys.stop_tile(Vector2(3.6, 3.0), Vector2i(2, 3), Vector2i(1, 0), [-10, -10, 10, 10]) == Vector2i(4, 3), "walk stop tile")
	check(Keys.stop_tile(Vector2(10.0, 3.0), Vector2i(10, 3), Vector2i(1, 0), [-10, -10, 10, 10]) == Vector2i(10, 3), "stop tile left map bounds")
	var p8 := Color8(roundi(Look.PLATE.r * 255), roundi(Look.PLATE.g * 255), roundi(Look.PLATE.b * 255))
	check((p8.r8 + p8.g8 + p8.b8) / 3.0 < 80.0 and Look.PLATE.a >= 0.9, "the plate isn't dark enough for check_frame.py: %s" % Look.PLATE)
	var over_grass := Look.INK.lerp(Color8(150, 220, 110), 1.0 - Look.PLATE_ALPHA)  # over the brightest grass
	check((over_grass.r8 + over_grass.g8 + over_grass.b8) / 3.0 < 80.0, "the plate over grass isn't dark: %s" % over_grass)
	for cap in [Look.CAP_BG, Look.KEY]:
		check(cap.r8 > 225 and cap.g8 > 220 and cap.b8 > 200 and cap.b8 < 235, "a keycap isn't check_frame.py's ivory: %s" % cap)
	check(Look.EDGE.r > Look.EDGE.g and Look.EDGE.g > Look.EDGE.b and Look.INK.b > Look.INK.r,
			"the plate isn't alpine twilight slate with a pale-gold rim")
	check(Look.contrast(Look.DOCK_TEXT, Look.DOCK_INK) >= 7.0 and Look.contrast(Look.DOCK_MUTED, Look.DOCK_INK) >= 4.5,
			"twilight dock contrast fell short")
	check(MapView.fog_alpha(0.0) <= 0.3 and MapView.fog_alpha(0.42) >= 0.44, "the fog isn't light by day and deep by night: %s %s"
			% [MapView.fog_alpha(0.0), MapView.fog_alpha(0.42)])

	# free-body (engine 96): "Today's plan" panel notes the earlier plan does not run
	var Words = load("res://scripts/inhabit_ui.gd")
	var Inhabitant = load("res://scripts/ctl_inhabitant.gd")
	check(not Inhabitant.is_free_body({}, [], 1), "plain world marked free-body")
	check(Inhabitant.is_free_body({"world": {"free": true}}, [], 1), "welcome world.free not detected")
	check(Inhabitant.is_free_body({"stakes": {"hold": {"free": true}}}, [], 1), "welcome stakes.hold.free not detected")
	check(Inhabitant.is_free_body({}, [{"kind": "wake", "actor": 1, "data": {"free": 1}}], 1), "wake free event not detected")
	check(not Inhabitant.is_free_body({}, [{"kind": "wake", "actor": 2, "data": {"free": 1}}], 1), "another villager's wake marked free")
	var fp_empty: String = Words.plan({"tick": 60, "plan": []}, 144, names, true)
	var fp_old: String = Words.plan({"tick": 60, "plan": [{"start_h": 8, "end_h": 12, "activity": "work"}]}, 144, names, true)
	check("Your body is yours" in fp_empty and "does not run" in fp_old and "work" in fp_old,
			"free-body plan wording: %s | %s" % [fp_empty, fp_old])
	check(Inhabitant.talk_placeholder(false, false) == "say something"
			and "yes/no" in Inhabitant.talk_placeholder(true, false)
			and "food/coin" in Inhabitant.talk_placeholder(false, true)
			and "yes/no" in Inhabitant.talk_placeholder(true, true) and "food/coin" in Inhabitant.talk_placeholder(true, true),
			"talk_placeholder for typed-acts")

	# 2026-12-20, Stardew's grammar: the keys' plate names no E and no number (map_view.game_hints: WASD, Space, Enter,
	# M, J), and is never wider than the widest the pockets strip leaves room for (pockets_bar.KEY_HINTS, which is that
	# widest plate), in one row or in the two a narrow screen takes (Look.key_rows)
	var widest: float = Look.keys_width(Pockets.KEY_HINTS)
	check(MapView.game_hints(false) == Pockets.KEY_HINTS, "the pockets' room isn't the widest plate: %s" % [Pockets.KEY_HINTS])
	for open in [false, true]:
		var hints: Array = MapView.game_hints(open)
		check(Look.keys_width(hints) <= widest + 0.01, "the keys' plate (open %s) is wider than the strip allows" % open)
		for h in hints:
			var k := str(h[0])
			check(not k in ["E", "Y", "N", "H", "O"] and not k.is_valid_int() and not k.contains("Shift"),
					"the keys' plate names a key the clean view has not: %s" % [h])
		for w in [640.0, 800.0, 1280.0]:
			var rows: Array = Look.key_rows(hints, w)
			check(Look.keys_plate(rows).x <= Look.keys_plate(Look.key_rows(Pockets.KEY_HINTS, w)).x + 0.01,
					"the keys' plate (open %s) at %d is wider than the strip allows" % [open, w])

	# Wave E C-EI: Engine 157's offers off the person buttons, the act fields read off the welcome, and the controller's
	# words and gates for Engine 157 (test_e157_integration.gd too)
	var ci_names := {3: "Roellen Kaorri"}
	check(LiveClient.menu({"offer": {"work_for": [3], "sell_food": [5], "give_chest": []}}).is_empty(), "Engine 157's offers as person buttons")
	var ci_lc := LiveClient.new()
	check(not ci_lc.supports_act_field("for"), "an act field before a welcome")
	ci_lc.welcome = {"verbs": {"act": {"action": [], "for": [0, 9]}}}
	check(ci_lc.supports_act_field("for") and not ci_lc.supports_act_field("count"), "supports_act_field")
	var ci_e := {"id": 1, "kind": "produce", "tick": 80, "origin": "rule", "actor": 0, "parents": [], "data": {"food": 3, "source": 30, "for": 3}}
	check(str(Inhabitant.own_e157_words(ci_e, 0, ci_names).get("line", "")) == "Worked the field for Roellen Kaorri: 3 food"
			and Inhabitant.own_e157_words(ci_e, 3, ci_names).is_empty(), "the work-for yield's words")
	var ci_g := ci_e.merged({"kind": "receipt", "data": {"action": "give_chest", "ok": true, "why": "gave to the village", "what": "food", "count": 1}}, true)
	check(str(Inhabitant.own_e157_words(ci_g, 0, ci_names).get("line", "")) == "You gave 1 food to the granary.", "a gift's words")
	check(not (Inhabitant.board_view({"offer": {"give_chest": []}}, false)["offer"] as Dictionary).has("give_chest"), "gift chips without `what`")
	check(Inhabitant.full_source_reason({"room": 2, "working": 2}) == "no room"
			and Inhabitant.full_source_reason({"kind": "plot", "room": 2, "working": 2}, {"plot": {"job": "farmer"}}, "crafter") == "no room"
			and Inhabitant.full_source_reason({"kind": "plot", "room": 2, "working": 2}, {"plot": {"job": "farmer"}}, "farmer") == ""
			and Inhabitant.full_source_reason({"kind": "tree", "stock": 0, "room": 2, "working": 2}, {"tree": {"job": "woodcutter"}}, "woodcutter") == "nothing left"
			and Inhabitant.full_source_reason({"room": 2, "working": 1}) == "",
			"a full source's reason (§3.6)")
	check(Inhabitant.works_at({"work": {"source": 4, "progress": 0}}, 4) and not Inhabitant.works_at({"work": {"source": 4}}, 5)
			and not Inhabitant.works_at({"work": "busy"}, 4) and not Inhabitant.works_at({}, 4), "your own work's source (§3.6)")

	# playtest P2-1: a line of your own body's says "You answer", "You don't answer", "You tell" and "You say", never
	# "You answers"; everyone else's keeps its -s ("Ari Kaor answers", "doesn't answer", "tells", "says")
	var say := func(kind: String, actor: int, data: Dictionary) -> String:  # `me`, above: you are Mimi Sasa, id 1
		return Words.describe({"kind": kind, "actor": actor, "origin": "mind", "tick": 49, "data": data}, me, names)
	var heard_by := {
		"your answer in the backlog (turn heard)": [say.call("voiced", 1, {"to": 4, "says": "I hear you.", "turn": "heard"}),
				"You answer Ari Kaor: “I hear you.”"],
		"your line passed on": [say.call("voiced", 1, {"to": 4, "says": "Take this wood."}), "You tell Ari Kaor: “Take this wood.”"],
		"your line seen from afar": [say.call("voiced", 1, {"to": 4}), "You say something to Ari Kaor, too far off to hear."],
		"their answer passed on": [say.call("voiced", 4, {"to": 5, "says": "I hear you.", "turn": "heard"}),
				"Ari Kaor answers Bo Lumi: “I hear you.”"],
		"their line passed on to you": [say.call("voiced", 4, {"to": 1, "says": "Take this wood."}), "Ari Kaor tells you: “Take this wood.”"],
		"their line seen from afar": [say.call("voiced", 4, {"to": 5}), "Ari Kaor says something to Bo Lumi, too far off to hear."],
		"your reply": [say.call("reply", 1, {"with": 4, "says": "Not today."}), "You answer Ari Kaor: “Not today.”"],
		"your reply, nothing said": [say.call("reply", 1, {"with": 4, "says": ""}), "You don't answer."],
		"your reply seen from afar": [say.call("reply", 1, {"with": 4}), "You answer Ari Kaor, too far off to hear."],
		"their reply to you": [say.call("reply", 4, {"with": 1, "says": "Not today."}), "[color=#f0c060]Ari Kaor answers: “Not today.”[/color]"],
		"their reply to another": [say.call("reply", 4, {"with": 5, "says": "Not today."}), "Ari Kaor answers Bo Lumi: “Not today.”"],
		"their reply, nothing said": [say.call("reply", 4, {"with": 1, "says": ""}), "Ari Kaor doesn't answer."],
		"their reply seen from afar": [say.call("reply", 4, {"with": 1}), "Ari Kaor answers you, too far off to hear."],
		"your words": [say.call("said", 1, {"with": 4, "text": "Good morning."}), "You say to Ari Kaor: “Good morning.”"],
		"your words seen from afar": [say.call("said", 1, {"with": 4}), "You say something to Ari Kaor, too far off to hear."],
		"their words": [say.call("said", 4, {"with": 1, "text": "Good morning."}), "Ari Kaor says to you: “Good morning.”"],
		"their words seen from afar": [say.call("said", 4, {"with": 5}), "Ari Kaor says something to Bo Lumi, too far off to hear."],
	}
	for what in heard_by:
		var line_now: String = heard_by[what][0]
		check(line_now == heard_by[what][1], "%s: '%s', not '%s'" % [what, line_now, heard_by[what][1]])
		if line_now.begins_with("You "):
			for wrong in ["You answers", "You tells", "You says", "You doesn't"]:
				check(not line_now.contains(wrong), "%s: '%s' says '%s'" % [what, line_now, wrong])

	if bad.is_empty():
		print("game rules: ok (nearest listener, a name directs the line, the chat's lines, the status line, the look's contrast,"
				+ " the keys' plate without E, your own lines as 'You answer' / 'You don't answer' / 'You tell' / 'You say')")
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)
