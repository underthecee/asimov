# Headless, no server:  godot --headless --path client/godot --script res://tests/test_story_thread.gd
# The player's one live thread (story_thread.gd; Lane 9 slice A): which of the body's stakes it follows, most
# pressing first (an ask, a promise owed you, one you owe, a fire today, a fever, else a quiet day), its three
# beats as the body finds, reaches and talks with the one it is about, how a thread handed back as `prior` is kept
# until it closes and then shows settled for an hour (its line never heading with the stake as still standing: no
# "Out of food · Food in hand"), and the conversation starters drawn from the same stakes.
extends SceneTree

const Story := preload("res://scripts/story_thread.gd")
const Card := preload("res://scripts/onboard_card.gd")

const DAY := 144
const KEYS := ["id", "kind", "headline", "beat", "beat_text", "target_id", "target_place", "done", "since"]
const FONT_HAS := "·…—–“”−’›×•"

var bad := []
var seen_threads := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func thread(me: Dictionary, v: Dictionary, evs: Array, talked: Dictionary, prior: Dictionary = {}, listener := -1) -> Dictionary:
	var t := Story.active_thread(me, v, evs, NAMES, DAY, talked, prior, listener)
	if not t.is_empty():
		seen_threads.append(t)
	return t


const NAMES := {1: "Mimi Sasa", 4: "Ari Kaor", 5: "Bo Lumi", 6: "Cal Vota", 9: "Dena Roelmi"}


func contract(id: int, tick: int, by: int, to: int, what: Dictionary, due, kind := "hand") -> Dictionary:
	return {"id": id, "kind": "contract", "tick": tick, "data": {"parties": [by, to], "clauses": [
		{"by": by, "to": to, "kind": kind, "what": what, "due": due, "state": "open"}]}}


func _init() -> void:
	var me := {"id": 1, "name": "Mimi Sasa", "role": "farmer", "family": 2, "home": "house_3"}
	var ari := {"id": 4, "name": "Ari Kaor"}
	var bo_asleep := {"id": 5, "name": "Bo Lumi", "asleep": true}
	var base := {"tick": 30, "place": "plaza", "asleep": false, "present": [], "food": 3, "coin": 12}

	# 1. No body, no view, or asleep: no thread.
	check(Story.active_thread({}, base, [], NAMES, DAY, {}).is_empty(), "a thread without a body")
	check(Story.active_thread(me, {}, [], NAMES, DAY, {}).is_empty(), "a thread without a view")
	var asleep := base.duplicate()
	asleep["asleep"] = true
	check(Story.active_thread(me, asleep, [], NAMES, DAY, {}).is_empty(), "a thread while asleep")

	# 2. A quiet day: greet someone, then go to the market; the headline follows the hour.
	var t := thread(me, base, [], {})
	check(t["kind"] == "quiet_morning" and t["id"] == "morning" and t["beat"] == 1, "quiet day, nobody here: " + str(t))
	check(t["headline"] == "Morning in Aorangi", "05:00 isn't morning: " + str(t["headline"]))
	check(t["beat_text"] == "Greet someone nearby" and t["target_id"] == -1 and t["target_place"] == "plaza",
			"nobody here sends you to the plaza: " + str(t))
	var v := base.duplicate()
	v["present"] = [bo_asleep, ari]
	t = thread(me, v, [], {})
	check(t["target_id"] == 4 and t["target_place"] == "", "the first one awake here is whom to greet: " + str(t))
	check(t["beat_text"] == "Say hello to Ari", "whom to greet, by name: " + str(t))
	t = thread(me, v, [], {5: true})
	check(t["beat"] == 2 and t["beat_text"] == "Visit the market or strike a deal" and t["target_place"] == "market",
			"after a talk, the market: " + str(t))
	var late := base.duplicate()
	late["tick"] = DAY + 80
	check(thread(me, late, [], {})["headline"] == "Afternoon in Aorangi", "13:20 isn't afternoon")
	late["tick"] = DAY + 120
	check(thread(me, late, [], {})["headline"] == "Evening in Aorangi", "20:00 isn't evening")

	# 3. An ask waiting on you: find them, answer them; once it is gone, answered, for an hour of the clock.
	var asked := base.duplicate()
	asked["asks"] = [{"from": 6, "name": "Cal Vota", "action": "give_food", "says": "Spare a bite?", "until": 40},
			{"from": 4, "name": "Ari Kaor", "action": "give_coin", "until": 34}]
	t = thread(me, asked, [], {})
	check(t["kind"] == "ask" and t["id"] == "ask:4" and t["headline"] == "Ari is waiting on you",
			"the ask that lapses first: " + str(t))
	check(t["beat"] == 1 and t["beat_text"] == "Find Ari" and t["target_id"] == 4, "an asker out of reach: " + str(t))
	asked["present"] = [ari]
	t = thread(me, asked, [], {})
	check(t["beat"] == 2 and t["beat_text"] == "Give Ari an answer", "an asker in reach: " + str(t))
	var answered := base.duplicate()
	answered["tick"] = 33
	answered["asks"] = [asked["asks"][0]]
	# an ask that lapsed without an agree/decline receipt drops cleanly rather than claiming "Answered"
	var lapsed := thread(me, answered, [], {}, t)
	check(lapsed["id"] == "ask:6" and not lapsed["done"], "a lapsed ask claimed to be answered: " + str(lapsed))
	var agree_rcpt := [{"id": 9, "kind": "receipt", "tick": 33, "actor": 1, "data": {"action": "agree", "to": 4, "why": "said yes", "ok": true}}]
	var done := thread(me, answered, agree_rcpt, {}, t)
	check(done["id"] == "ask:4" and done["kind"] == "ask" and done["done"] and done["beat"] == 3
			and done["beat_text"] == "Answered Ari" and done["since"] == 33, "the ask answered: " + str(done))
	answered["tick"] = 38
	check(thread(me, answered, agree_rcpt, {}, done) == done, "a settled thread didn't hold for the hour")
	answered["tick"] = 39
	t = thread(me, answered, agree_rcpt, {}, done)
	check(t["id"] == "ask:6" and not t["done"], "after the hour, the next ask: " + str(t))

	# 3b. A settled thread's hour gives way at once to an ask that came in after it settled (not one already waiting).
	var answered2 := answered.duplicate()
	answered2["tick"] = 35
	answered2["asks"] = [asked["asks"][0], {"from": 5, "name": "Bo Lumi", "action": "give_food", "until": 41}]
	var bo_asks := agree_rcpt + [{"id": 11, "kind": "ask", "tick": 35, "actor": 5, "data": {"action": "give_food", "to": 1}}]
	t = thread(me, answered2, bo_asks, {}, done)
	check(t["kind"] == "ask" and not t["done"] and t["id"] == "ask:6", "a new ask didn't cut the settled hour short: " + str(t))
	var someone_else := agree_rcpt + [{"id": 11, "kind": "ask", "tick": 35, "actor": 5, "data": {"action": "give_food", "to": 9}}]
	check(thread(me, answered2, someone_else, {}, done) == done, "an ask to someone else cut the hour short")
	var older := agree_rcpt + [{"id": 8, "kind": "ask", "tick": 30, "actor": 6, "data": {"action": "give_food", "to": 1}}]
	var held := answered.duplicate()
	held["tick"] = 35
	check(thread(me, held, older, {}, done) == done, "an ask already waiting when it settled cut the hour short")
	var only_new := answered.duplicate()
	only_new["tick"] = 36
	only_new["asks"] = [{"from": 5, "name": "Bo Lumi", "action": "give_food", "until": 42}]
	t = thread(me, only_new, agree_rcpt + [{"id": 12, "kind": "ask", "tick": 36, "actor": 5, "data": {"action": "give_food", "to": 1}}], {}, done)
	check(t["id"] == "ask:5" and t["beat"] == 1 and t["target_id"] == 5, "the new ask isn't the one shown: " + str(t))

	# 4. A promise owed you: find them (where they were seen), hear them out, settle it; kept, settled.
	var evs := [contract(10, 5, 4, 1, {"food": 2}, 72)]
	t = thread(me, base, evs, {})
	check(t["kind"] == "debt_owed" and t["id"] == "owed:4" and t["headline"] == "Ari owes you 2 food by noon",
			"owed: " + str(t))
	check(t["beat"] == 1 and t["beat_text"] == "Find Ari" and t["target_id"] == 4, "owed, out of sight: " + str(t))
	var seen := base.duplicate()
	seen["seen"] = [{"id": 4, "name": "Ari Kaor", "place": "market"}]
	t = thread(me, seen, evs, {})
	check(t["beat_text"] == "Find Ari at the market" and t["target_place"] == "market", "owed, seen at the market: " + str(t))
	var walked := evs + [{"id": 11, "kind": "arrive", "tick": 20, "actor": 4, "data": {"place": "well"}}]
	check(thread(me, base, walked, {})["beat_text"] == "Find Ari at the well", "owed, last seen arriving at the well")
	v = base.duplicate()
	v["present"] = [ari]
	t = thread(me, v, evs, {})
	check(t["beat"] == 2 and t["beat_text"] == "Hear Ari out" and t["target_place"] == "", "owed, here: " + str(t))
	t = thread(me, v, evs, {4: true})
	check(t["beat"] == 3 and t["beat_text"] == "Settle, trade, or let it slide" and not t["done"], "owed, talked: " + str(t))
	var kept := evs + [{"id": 12, "kind": "kept", "tick": 31, "actor": 4, "data": {"contract": 10, "clause": 0}}]
	v["tick"] = 31
	done = thread(me, v, kept, {4: true}, t)
	check(done["done"] and done["id"] == "owed:4" and done["beat_text"] == "Settled with Ari", "owed, kept: " + str(done))
	check(thread(me, v, kept, {4: true})["kind"] == "quiet_morning", "a kept promise still a thread with no prior")
	# a broken promise (either way) must never claim "Settled"
	var broken := evs + [{"id": 12, "kind": "breach", "tick": 31, "actor": 4, "data": {"contract": 10, "clause": 0}}]
	var after_breach := thread(me, v, broken, {4: true}, t)
	check(not after_breach["done"] and after_breach["id"] != "owed:4", "broken owed promise claimed settled: " + str(after_breach))
	var owe_c := [contract(22, 5, 1, 5, {"coin": 2}, 72)]
	var owe_t := thread(me, base, owe_c, {5: true})
	var owe_breach := owe_c + [{"id": 23, "kind": "breach", "tick": 31, "actor": 1, "data": {"contract": 22, "clause": 0}}]
	var after_owe_breach := thread(me, v, owe_breach, {5: true}, owe_t)
	check(not after_owe_breach["done"] and after_owe_breach["id"] != "owe:5", "broken owe promise claimed settled: " + str(after_owe_breach))
	var due := [contract(10, 5, 4, 1, {"coin": 3}, DAY + 108), contract(13, 5, 9, 1, {}, 2 * DAY + 130, "come")]
	t = thread(me, base, due, {})
	check(t["headline"] == "Ari owes you 3 coin by dusk tomorrow", "the sooner of two, due tomorrow: " + str(t))
	t = thread(me, base, [due[1]], {})
	check(t["headline"] == "Dena owes you a visit by 21:40 on Day 3", "a visit, on a later day: " + str(t))

	# 5. A promise you owe.
	evs = [contract(20, 5, 1, 5, {"food": 1, "coin": 3}, 108)]
	t = thread(me, base, evs, {})
	check(t["kind"] == "debt_owe" and t["id"] == "owe:5" and t["headline"] == "You owe Bo 1 food and 3 coin by dusk"
			and t["beat_text"] == "Find Bo", "owe: " + str(t))
	v = base.duplicate()
	v["present"] = [{"id": 5, "name": "Bo Lumi"}]
	check(thread(me, v, evs, {})["beat_text"] == "Talk with Bo", "owe, here")
	check(thread(me, v, evs, {5: true})["beat_text"] == "Pay, trade, or ask for time", "owe, talked")
	v["present"] = [bo_asleep]
	check(thread(me, v, evs, {})["beat"] == 1, "someone asleep here can't be talked with")
	check(thread(me, base, [contract(21, 5, 1, 5, {"food": 1, "wood": 2, "coin": 3}, null)], {})["headline"]
			== "You owe Bo 1 food, 3 coin and 2 wood", "three goods, no due time left")

	# 6. Most pressing first, and a thread in hand is followed rather than dropped for a newer one.
	var all_of_it := asked.duplicate()
	all_of_it["present"] = []
	all_of_it["sick"] = 2
	var stakes := [contract(10, 5, 4, 1, {"food": 2}, 72), contract(20, 5, 1, 5, {"coin": 1}, 108),
			{"id": 30, "kind": "fire", "tick": 25, "actor": null, "data": {"family": 7}}]
	check(thread(me, all_of_it, stakes, {})["kind"] == "ask", "an ask isn't first")
	all_of_it.erase("asks")
	check(thread(me, all_of_it, stakes, {})["kind"] == "debt_owed", "owed isn't second")
	check(thread(me, all_of_it, stakes.slice(1), {})["kind"] == "debt_owe", "owe isn't third")
	check(thread(me, all_of_it, stakes.slice(2), {})["kind"] == "fire", "a fire isn't fourth")
	check(thread(me, all_of_it, [], {})["kind"] == "sick", "a fever isn't fifth")
	var owing := thread(me, base, [stakes[1]], {})
	t = thread(me, asked, [stakes[1]], {}, owing)
	check(t["id"] == "owe:5" and not t["done"], "an ask took over a promise in hand: " + str(t))
	var quiet := thread(me, base, [], {})
	check(thread(me, asked, [], {}, quiet)["kind"] == "ask", "a quiet day held off an ask")

	# 7. A fire today: check on a neighbour, share or deal; a hand lent settles it. Not after a day.
	var fire := [{"id": 30, "kind": "fire", "tick": 25, "actor": null, "data": {"family": 7}}]
	t = thread(me, base, fire, {})
	check(t["id"] == "fire:25" and t["headline"] == "Smoke in Aorangi" and t["beat"] == 1
			and t["beat_text"] == "Check on a neighbour" and t["target_place"] == "plaza" and t["target_id"] == -1,
			"a fire: " + str(t))
	var mine := [{"id": 31, "kind": "fire", "tick": 26, "actor": null, "data": {"family": 2}}]
	check(thread(me, base, mine, {})["headline"] == "Your home saw fire", "your family's fire")
	t = thread(me, base, fire, {4: true})
	check(t["beat"] == 2 and t["beat_text"] == "Share food or strike a deal", "a fire, after a talk: " + str(t))
	var gave := fire + [{"id": 32, "kind": "receipt", "tick": 29, "actor": 1, "data": {"action": "give_food", "ok": true}}]
	done = thread(me, base, gave, {4: true}, t)
	check(done["done"] and done["beat_text"] == "A hand lent" and done["id"] == "fire:25", "a fire, helped: " + str(done))
	check(thread(me, base, gave, {})["kind"] == "quiet_morning", "a fire you helped with came back")
	var before := [{"id": 32, "kind": "receipt", "tick": 20, "actor": 1, "data": {"action": "give_food", "ok": true}}] + fire
	check(thread(me, base, before, {})["kind"] == "fire", "a gift before the fire counted as help")
	var dealt := fire + [{"id": 33, "kind": "deal", "tick": 28, "actor": 4, "data": {"from": 4, "to": 1, "ok": true}}]
	check(thread(me, base, dealt, {})["kind"] == "quiet_morning", "a deal after the fire didn't settle it")
	var later := base.duplicate()
	later["tick"] = 25 + DAY
	check(thread(me, later, fire, {})["kind"] == "quiet_morning", "a fire a day old")
	check(thread(me, later, fire, {}, thread(me, base, fire, {}))["kind"] == "quiet_morning", "a day-old fire held as prior")

	# 8. A fever: yours or a neighbour's; find remedy, take it or bring it; easing once it passes.
	var ill := base.duplicate()
	ill["sick"] = 2
	ill["goods"] = {"wood": 0, "tools": 0, "remedy": 0}
	t = thread(me, ill, [], {})
	check(t["id"] == "sick:1" and t["headline"] == "Fever" and t["beat"] == 1
			and t["beat_text"] == "Find remedy at the market" and t["target_place"] == "market", "your fever: " + str(t))
	ill["goods"] = {"remedy": 1}
	t = thread(me, ill, [], {})
	check(t["beat"] == 2 and t["beat_text"] == "Take remedy", "your fever, remedy in hand: " + str(t))
	var well := ill.duplicate()
	well["sick"] = 0
	done = thread(me, well, [], {}, t)
	check(done["done"] and done["beat_text"] == "Fever easing" and done["id"] == "sick:1", "your fever, passed: " + str(done))
	var bo_ill := {"id": 5, "name": "Bo Lumi", "sick": true}
	v = base.duplicate()
	v["present"] = [bo_ill]
	t = thread(me, v, [], {})
	check(t["id"] == "sick:5" and t["headline"] == "Bo is feverish" and t["beat_text"] == "Find remedy at the market",
			"a neighbour's fever, no remedy: " + str(t))
	v["goods"] = {"remedy": 2}
	t = thread(me, v, [], {})
	check(t["beat_text"] == "Bring remedy to Bo" and t["target_id"] == 5, "a neighbour's fever, remedy in hand: " + str(t))
	v["present"] = [{"id": 5, "name": "Bo Lumi"}]
	var eased := thread(me, v, [], {}, t)
	check(eased["done"] and eased["beat_text"] == "Fever easing" and eased["headline"] == "Bo was feverish",
			"a neighbour's fever, passed (no \"Bo is feverish\" beside its easing): " + str(eased))
	v["present"] = []
	check(thread(me, v, [], {}, t)["kind"] == "quiet_morning", "a neighbour gone from sight, yet still their fever")
	v["present"] = [{"id": 5, "name": "Bo Lumi", "sick": true, "asleep": true}]
	check(thread(me, v, [], {})["kind"] == "quiet_morning", "a neighbour asleep is no fever to tend")
	var seen_sick := base.duplicate()
	seen_sick["seen"] = [{"id": 5, "name": "Bo Lumi", "sick": true, "place": "well"}]
	t = thread(me, seen_sick, [], {})
	check(t["kind"] == "sick" and t["id"] == "sick:5" and t["headline"] == "Bo is feverish",
			"a sick neighbour in sight fell back to quiet_morning: " + str(t))
	seen_sick["goods"] = {"remedy": 1}
	t = thread(me, seen_sick, [], {})
	check(t["target_id"] == 5 and t["target_place"] == "well", "sick neighbour in sight lost their place: " + str(t))
	# distant `seen` omits `asleep`: a sick villager standing inside a house_* from afar is not assumed awake
	var seen_house := base.duplicate()
	seen_house["seen"] = [{"id": 5, "name": "Bo Lumi", "sick": true, "place": "house_2"}]
	check(thread(me, seen_house, [], {})["kind"] == "quiet_morning", "distant sick sleeper in house counted as awake")

	# 8b. Unmended broken words beat quiet_morning and settle only when mended.
	var broke_evs := [contract(40, 5, 1, 5, {"coin": 2}, 20),
			{"id": 41, "kind": "breach", "tick": 22, "actor": 1, "data": {"contract": 40, "clause": 0, "to": 5}}]
	t = thread(me, base, broke_evs, {})
	check(t["kind"] == "broken_word" and t["id"] == "broke:5" and t["headline"] == "Make good with Bo"
			and t["beat"] == 1 and not t["done"], "unmended broke_to: " + str(t))
	v = base.duplicate()
	v["present"] = [{"id": 5, "name": "Bo Lumi"}]
	check(thread(me, v, broke_evs, {}, t)["beat"] == 2, "broke_to in reach")
	t = thread(me, v, broke_evs, {5: true}, t)
	check(t["beat"] == 3 and t["beat_text"] == "Settle or clear the air", "broke_to talked: " + str(t))
	var mended_evs := broke_evs + [{"id": 42, "kind": "mended", "tick": 32, "actor": 1,
			"data": {"contract": 40, "clause": 0, "breach": 41, "to": 5}}]
	v["tick"] = 32
	done = thread(me, v, mended_evs, {5: true}, t)
	check(done["done"] and done["id"] == "broke:5" and done["beat_text"] == "Made good with Bo",
			"broke_to mended: " + str(done))
	var broken_by_evs := [contract(43, 5, 4, 1, {"food": 1}, 20),
			{"id": 44, "kind": "breach", "tick": 22, "actor": 4, "data": {"contract": 43, "clause": 0, "to": 1}}]
	t = thread(me, base, broken_by_evs, {})
	check(t["kind"] == "broken_word" and t["id"] == "broken_by:4" and t["headline"] == "Ari broke their word",
			"unmended broken_by: " + str(t))

	# 8c. Real shortages (out of food, or trade good needed) beat quiet_morning and settle once stocked.
	var no_food := base.duplicate()
	no_food["food"] = 0
	no_food["coin"] = 10
	no_food["food_price"] = 4
	t = thread(me, no_food, [], {})
	check(t["kind"] == "shortage" and t["id"] == "shortage:food" and t["headline"] == "Out of food"
			and t["target_place"] == "market", "out of food with coin: " + str(t))
	var fed := no_food.duplicate()
	fed["food"] = 1
	done = thread(me, fed, [], {}, t)
	check(done["done"] and done["beat_text"] == "Food in hand", "out of food settled: " + str(done))
	# Wave E playtest §3.8: the settled line (map_view: headline · beat) said "Out of food · Food in hand"; it says what
	# the thread was, over, beside what settled it
	check(done["headline"] == "Ran out of food" and line_of(done) == "Ran out of food  ·  Food in hand"
			and not line_of(done).contains("Out of food"), "out of food settled, both at once: " + line_of(done))
	# it holds the hour as settled, food still in hand; after the hour, out of food again is a fresh thread, open
	var still_fed := fed.duplicate()
	still_fed["tick"] = 30 + Story._hold(DAY) - 1
	check(thread(me, still_fed, [], {}, done) == done, "the settled food thread didn't hold for the hour")
	var empty_again := no_food.duplicate()
	empty_again["tick"] = 30 + Story._hold(DAY)
	t = thread(me, empty_again, [], {}, done)
	check(t["id"] == "shortage:food" and not t["done"] and t["headline"] == "Out of food" and t["beat"] == 1,
			"out of food again after the hour: " + str(t))
	# settled from its second beat (at the stall, bought there) it reads the same
	var at_stall := thread(me, no_food.merged({"place": "market"}, true), [], {})
	check(at_stall["beat"] == 2 and at_stall["beat_text"] == "Buy food at the stall", "out of food at the market: " + str(at_stall))
	done = thread(me, no_food.merged({"place": "market", "food": 2}, true), [], {}, at_stall)
	check(done["done"] and line_of(done) == "Ran out of food  ·  Food in hand", "out of food settled at the stall: " + str(done))
	var broke_hungry := base.duplicate()
	broke_hungry["food"] = 0
	broke_hungry["coin"] = 0
	broke_hungry["food_price"] = 4
	broke_hungry["present"] = [ari]
	t = thread(me, broke_hungry, [], {})
	check(t["kind"] == "shortage" and t["target_id"] == 4 and "neighbour" in t["beat_text"],
			"out of food with no coin: " + str(t))
	var need_tools := base.duplicate()
	need_tools["need"] = ["tools"]
	t = thread(me, need_tools, [], {})
	check(t["kind"] == "shortage" and t["id"] == "shortage:tools" and t["headline"] == "Short of tools"
			and t["target_place"] == "market", "short of trade good: " + str(t))
	var stocked := base.duplicate()
	stocked["need"] = []
	done = thread(me, stocked, [], {}, t)
	check(done["done"] and done["beat_text"] == "Stocked up", "shortage good settled: " + str(done))
	check(done["headline"] == "Ran short of tools" and line_of(done) == "Ran short of tools  ·  Stocked up",
			"short of a good settled, both at once: " + line_of(done))
	# shortage gives way to higher stakes (fire / sick)
	var sick_and_short := need_tools.duplicate()
	sick_and_short["sick"] = 1
	check(thread(me, sick_and_short, [], {})["kind"] == "sick", "shortage overrode fever")
	var s_food := Story.starters({"kind": "shortage", "id": "shortage:food"}, 4, "Ari Kaor", {}, [], {}, base, 1)
	check(s_food[0]["label"] == "Ask for food", "shortage food starter: " + str(s_food))
	var s_tools := Story.starters({"kind": "shortage", "id": "shortage:tools"}, 4, "Ari Kaor", {}, [], {}, base, 1)
	check(s_tools[0]["label"] == "Ask about tools", "shortage good starter: " + str(s_tools))

	# 9. The same inputs give the same thread; a long name keeps the headline short.
	check(thread(me, asked, stakes, {}) == thread(me, asked, stakes, {}), "the same inputs, two threads")
	var long_names := NAMES.duplicate()
	long_names[4] = "Ariadnemarysolveigkatherinelongname Kaor"
	t = Story.active_thread(me, base, [contract(10, 5, 4, 1, {"food": 2, "coin": 9}, DAY + 72)], long_names, DAY, {})
	check(t["headline"].length() <= 52 and t["headline"].ends_with("…"), "a long headline: " + str(t["headline"]))
	t = Story.active_thread(me, base, [contract(10, 5, 4, 1, {"food": 2}, DAY + 72)], {4: "Ariadnemarysolveigkat Kaor"}, DAY, {})
	check(t["headline"] == "Ariadnemarysolveigkat owes you 2 food", "the due time is dropped before the name: " + str(t["headline"]))
	seen_threads.append(t)

	# 10. Conversation starters.
	var sub := {10: [{"by": 4, "to": 1, "state": "open"}, {"by": 1, "to": 4, "state": "open"}],
			15: [{"by": 4, "to": 1, "state": "broken"}]}
	var s := Story.starters({}, 4, "Ari Kaor", sub, [], {}, base, 1)
	check(s.map(func(x): return x["label"]) == ["About the debt", "About what I owe", "Make it right"],
			"owed, owe, broken: " + str(s))
	s = Story.starters({}, 4, "Ari Kaor", {}, [{"from": 4, "until": 40}], {}, base, 1)
	check(s[0]["label"] == "Ask for details" and s.size() == 3, "an ask of theirs: " + str(s))
	s = Story.starters({}, 4, "Ari Kaor", {10: [{"by": 6, "to": 1, "state": "open"}]}, [{"from": 6}], {}, base, 1)
	check(s.size() == 2 and s[0]["label"] == "Check in" and s[0]["text"] == "How is your day going so far, Ari?",
			"someone else's stakes: " + str(s))
	s = Story.starters({"kind": "fire"}, 4, "Ari Kaor", {}, [], {"offer": [4]}, base, 1)
	check(s.map(func(x): return x["label"]) == ["About the fire", "Offer a trade", "Check in"], "fire and trade: " + str(s))
	v = base.duplicate()
	v["present"] = [{"id": 4, "name": "Ari Kaor", "sick": true}]
	s = Story.starters({}, 4, "Ari Kaor", {}, [], {"offer": [6]}, v, 1)
	check(s[0]["label"] == "Check on them" and not s.any(func(x): return x["label"] == "Offer a trade"),
			"them sick, no trade offered to them: " + str(s))
	s = Story.starters({"kind": "sick", "target_id": -1}, 4, "Ari Kaor", {}, [], {}, base, 1)
	check(s[0]["label"] == "Ask about remedy", "your own fever: " + str(s))
	s = Story.starters({}, 4, "", {}, [], {}, base, 1)
	check(s[0]["text"] == "How is your day going so far?", "no name: " + str(s))
	var everything := Story.starters({"kind": "fire"}, 4, "Ari Kaor", sub, [{"from": 4}], {"offer": [4]}, v, 1)
	check(everything.size() == 3 and everything[0]["label"] == "Ask for details", "the most to the point first: " + str(everything))
	# words-only + typed-acts starters: natural yes/no for standing asks, exact-count gift for owed debts
	var ta_ask := Story.starters({}, 4, "Ari Kaor", {}, [{"from": 4}], {}, base, 1, true, true, false)
	check(ta_ask.map(func(x): return x["label"]) == ["Say yes", "Not now", "Ask for details"], "typed answers ask starters: " + str(ta_ask))
	# Wave E C-E1b: their say-back standing (G1 puts it in view.asks; Engine 156 never does). The engine reads any line
	# to them as its answer (sim_typed._typed_file: the first ask from them), so no starter asks them about it, and a
	# typed answer says yes or no to what they read back (a yes books it), never "you can have it".
	var labels_of := func(xs: Array) -> Array: return xs.map(func(x): return x["label"])
	var sb_q := {"from": 4, "name": "Ari Kaor", "action": "sayback", "until": 40, "question": "Do you mean you'll bring me 2 food by noon tomorrow?"}
	var food_q := {"from": 4, "name": "Ari Kaor", "action": "ask_food", "until": 40}
	var sb_sets := []
	for wo in [false, true]:
		for ta in [false, true]:
			var sb_s := Story.starters({}, 4, "Ari Kaor", {}, [sb_q], {}, base, 1, wo, ta, false)
			sb_sets.append(sb_s)
			check(labels_of.call(sb_s) == (["Say yes", "Say no", "Check in"] if ta else ["Check in", "What's new?"]),
					"a say-back's starters (words only %s, typed answers %s): %s" % [wo, ta, sb_s])
			var as_goods := func(x): return x["label"] in ["Ask for details", "Not now"] or "what you need" in x["text"] or "have it" in x["text"] or "spare" in x["text"]
			check(not sb_s.any(as_goods), "a starter answers a say-back as an ask for goods: " + str(sb_s))
			if ta:
				check(sb_s[0]["text"] == "Yes, that's what I meant." and sb_s[1]["text"] == "No, that's not what I meant.",
						"a say-back's typed yes and no: " + str(sb_s))
			# the same world with a plain ask from them (Engine 156's only kind): as before
			var food_s := Story.starters({}, 4, "Ari Kaor", {}, [food_q], {}, base, 1, wo, ta, false)
			check(labels_of.call(food_s) == (["Say yes", "Not now", "Ask for details"] if ta and wo
					else (["Ask for details", "Say yes", "Not now"] if ta else ["Ask for details", "Check in", "What's new?"])),
					"a plain ask's starters changed (words only %s, typed answers %s): %s" % [wo, ta, food_s])
	check(sb_q.get("question") is String and Story.starters({}, 4, "Ari Kaor", {}, [sb_q.merged({"question": ""}, true)], {}, base, 1)
			.all(func(x): return x["label"] != "Ask for details"), "a say-back with no question: an ask for details")
	# the first ask from them is the one a line answers: a plain ask first keeps its starters, a say-back first takes them
	var food_first := Story.starters({}, 4, "Ari Kaor", {}, [food_q, sb_q], {}, base, 1, false, true, false)
	check(labels_of.call(food_first) == ["Ask for details", "Say yes", "Not now"] and food_first[1]["text"] == "Yes, you can have it.",
			"a plain ask first, a say-back after: " + str(food_first))
	var sb_first := Story.starters({}, 4, "Ari Kaor", {}, [sb_q, food_q], {}, base, 1, false, true, false)
	check(labels_of.call(sb_first) == ["Say yes", "Say no", "Check in"] and sb_first[0]["text"] == "Yes, that's what I meant.",
			"a say-back first, a plain ask after: " + str(sb_first))
	# someone else's say-back is no ask of Ari's; Ari's own plain ask still is
	var cal_sb := sb_q.merged({"from": 6, "name": "Cal Vota"}, true)
	check(labels_of.call(Story.starters({}, 4, "Ari Kaor", {}, [cal_sb], {}, base, 1, false, true, false)) == ["Check in", "What's new?"],
			"someone else's say-back reached Ari's starters")
	check(labels_of.call(Story.starters({}, 4, "Ari Kaor", {}, [cal_sb, food_q], {}, base, 1)) == ["Ask for details", "Check in", "What's new?"],
			"someone else's say-back hid Ari's plain ask")
	check(labels_of.call(Story.starters({}, 6, "Cal Vota", {}, [food_q, cal_sb], {}, base, 1)) == ["Check in", "What's new?"],
			"Cal's say-back, behind Ari's plain ask: an ask for details")
	# what stands between you still comes first after the yes and no
	var sb_owed := Story.starters({}, 4, "Ari Kaor", sub, [sb_q], {"offer": [4]}, base, 1, false, true, false)
	check(labels_of.call(sb_owed) == ["Say yes", "Say no", "About the debt"], "a say-back and a debt, typed: " + str(sb_owed))
	var sb_owed_w := Story.starters({}, 4, "Ari Kaor", sub, [sb_q], {"offer": [4]}, base, 1)
	check(labels_of.call(sb_owed_w) == ["About the debt", "About what I owe", "Make it right"], "a say-back and a debt: " + str(sb_owed_w))
	sb_sets.append_array([food_first, sb_first, sb_owed, sb_owed_w])
	for set in sb_sets:
		check(set.size() >= 2 and set.size() <= 3, "say-back starters not 2 to 3: " + str(set))
		for x in set:
			check(x["label"].length() <= 28 and x["text"].length() <= 90 and drawable(x["label"]) and drawable(x["text"]),
					"a say-back starter too long or undrawable: " + str(x))
	var ta_owe := Story.starters({}, 4, "Ari Kaor", {10: [{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 3}, "due": 108, "state": "open"}]}, [], {}, base, 1, true, false, true)
	check(ta_owe[0]["label"] == "Give 3 coin" and ta_owe[0]["text"] == "Here, take 3 coin.", "typed hands debt starter: " + str(ta_owe))
	# F1 (#226): Give chip only appears when soonest-due open debt to them is a single food/coin count <= 9
	var no_two := Story.starters({}, 4, "Ari Kaor", {10: [{"by": 1, "to": 4, "kind": "hand", "what": {"food": 1, "coin": 3}, "due": 72, "state": "open"}]}, [], {}, base, 1, true, false, true)
	check(no_two[0]["label"] == "About what I owe" and not no_two.any(func(x): return str(x["label"]).begins_with("Give ")),
			"two-good debt offered Give chip: " + str(no_two))
	var no_wood := Story.starters({}, 4, "Ari Kaor", {10: [{"by": 1, "to": 4, "kind": "hand", "what": {"wood": 2}, "due": 72, "state": "open"}]}, [], {}, base, 1, true, false, true)
	check(no_wood[0]["label"] == "About what I owe" and not no_wood.any(func(x): return str(x["label"]).begins_with("Give ")),
			"wood debt offered Give chip: " + str(no_wood))
	var no_big := Story.starters({}, 4, "Ari Kaor", {10: [{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 12}, "due": 72, "state": "open"}]}, [], {}, base, 1, true, false, true)
	check(no_big[0]["label"] == "About what I owe" and not no_big.any(func(x): return str(x["label"]).begins_with("Give ")),
			"12-coin debt offered Give chip: " + str(no_big))
	var max_nine := Story.starters({}, 4, "Ari Kaor", {10: [{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 9}, "due": 72, "state": "open"}]}, [], {}, base, 1, true, false, true)
	check(max_nine[0]["label"] == "Give 9 coin", "9-coin debt didn't offer Give chip: " + str(max_nine))
	# soonest-due wins over dict order (and tie-breaks by contract id, then clause index)
	var soonest_book := {
		20: [{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 5}, "due": 108, "state": "open"}],
		10: [{"by": 1, "to": 4, "kind": "hand", "what": {"food": 2}, "due": 72, "state": "open"}],
	}
	var soonest_st := Story.starters({}, 4, "Ari Kaor", soonest_book, [], {}, base, 1, true, false, true)
	check(soonest_st[0]["label"] == "Give 2 food" and soonest_st[0]["text"] == "Here, take 2 food.",
			"didn't pick soonest-due debt: " + str(soonest_st))
	var tie_book := {
		20: [{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 5}, "due": 72, "state": "open"}],
		10: [{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 2}, "due": 72, "state": "open"},
			{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 4}, "due": 72, "state": "open"}],
	}
	check(Story.starters({}, 4, "Ari Kaor", tie_book, [], {}, base, 1, true, false, true)[0]["label"] == "Give 2 coin",
			"didn't tie-break by contract id then clause index")
	# if soonest-due debt to them is ineligible (12 coin), do NOT skip to a later debt (2 coin)
	var blocked_soonest := {
		10: [{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 12}, "due": 72, "state": "open"}],
		20: [{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 2}, "due": 108, "state": "open"}],
	}
	var blocked_st := Story.starters({}, 4, "Ari Kaor", blocked_soonest, [], {}, base, 1, true, false, true)
	check(not blocked_st.any(func(x): return str(x["label"]).begins_with("Give ")),
			"skipped ineligible soonest debt to offer later debt: " + str(blocked_st))
	# debt owed to someone else in sub_promises must never produce a Give chip for Ari
	var wrong_to := {
		10: [{"by": 1, "to": 5, "kind": "hand", "what": {"coin": 2}, "due": 72, "state": "open"},
			{"by": 1, "to": 4, "kind": "hand", "what": {"coin": 4}, "due": 108, "state": "open"}],
	}
	var wrong_to_st := Story.starters({}, 4, "Ari Kaor", wrong_to, [], {}, base, 1, true, false, true)
	check(wrong_to_st[0]["label"] == "Give 4 coin", "picked debt owed to someone else: " + str(wrong_to_st))
	for set in [everything, s, Story.starters({}, 4, "Ari Kaor", sub, [], {}, base, 1)]:
		check(set.size() >= 2 and set.size() <= 3, "starters not 2 to 3: " + str(set))
		var labels := {}
		for x in set:
			check(x["label"].length() <= 28 and x["text"].length() <= 90, "a starter too long: " + str(x))
			check(not labels.has(x["label"]), "a starter twice: " + str(set))
			labels[x["label"]] = true
			check(drawable(x["label"]) and drawable(x["text"]), "a starter the font can't draw: " + str(x))

	# 12. One rule for whom to greet (onboard_card.greet): whom Enter would talk to (ctl_inhabitant.listener) when
	# awake beside you, as the arrival card's hello names them; else the first awake here. An entry without an id
	# is never indexed.
	var cal := {"id": 6, "name": "Cal Vota"}
	var three := base.duplicate()
	three["present"] = [bo_asleep, ari, cal]
	t = thread(me, three, [], {}, {}, 6)
	check(t["beat_text"] == "Say hello to Cal" and t["target_id"] == 6, "the thread greets someone Enter doesn't: " + str(t))
	var card_hi := str(Card.lines(me, [], three, [], NAMES, DAY, 6)[1][0])
	check(card_hi == "Cal Vota is right here. Say hello.", "the card greets someone else: " + str(card_hi))
	check(thread(me, three, [], {}, {}, 5)["target_id"] == 4, "a sleeping listener greeted")
	check(thread(me, three, [], {}, {}, -1)["target_id"] == 4, "no listener: the first awake here")
	var malformed := base.duplicate()
	malformed["present"] = [{"name": "No Id"}, {"asleep": false}, "not a dict", cal]
	malformed["seen"] = [{"name": "Far Off", "reach": true}]
	t = thread(me, malformed, [], {})
	check(t["kind"] == "quiet_morning" and t["target_id"] == 6 and t["beat_text"] == "Say hello to Cal",
			"a present entry without an id: " + str(t))
	malformed["present"] = [{"name": "No Id"}]
	t = thread(me, malformed, [], {})
	check(t["target_id"] == -1 and t["beat_text"] == "Greet someone nearby", "only an id-less entry: " + str(t))

	# 13. What the engine says of a debt and a meeting (test_player_pays, test_plans): a partial payment is
	# counted off (receipt `toward`, `pays`); a meeting is at its place and hour, not its grace deadline; the half a
	# breach voids is gone.
	var paid := [contract(692, 20, 1, 4, {"coin": 5}, 108),
		{"id": 706, "kind": "receipt", "tick": 25, "actor": 1, "data": {"action": "give_coin", "ok": true, "why": "paid",
			"to": 4, "coin": 2, "toward": [692, 0], "pays": 2}}]
	t = thread(me, three, paid, {})
	check(t["kind"] == "debt_owe" and t["headline"].begins_with("You owe Ari 3 coin"), "paying 2 of 5: " + str(t))
	var meet := [{"id": 723, "kind": "contract", "tick": 20, "actor": 4, "data": {"parties": [4, 1], "clauses": [
		{"by": 4, "to": 1, "kind": "come", "what": {}, "due": 114, "state": "open", "at": 108, "place": "woods", "time": "dusk"},
		{"by": 1, "to": 4, "kind": "come", "what": {}, "due": 114, "state": "open", "at": 108, "place": "woods", "time": "dusk",
			"mine": 1}]}}]
	t = thread(me, three, meet, {})
	check(t["kind"] == "debt_owed" and t["headline"] == "Meet Ari in the woods at dusk today", "a meeting: " + str(t))
	# Home appointments preserve place and time within 52 chars (both home_3 and shared home_0 with owner=3).
	var ro_names := {0: "Tariel Kaorri", 3: "Roellen Kaorri"}
	var ro_me := {"id": 0, "name": "Tariel Kaorri", "role": "farmer", "family": 0, "home": "home_0"}
	var ro_v := {"tick": 60, "place": "plaza", "asleep": false, "present": []}
	for hclause in [
		{"by": 3, "to": 0, "kind": "come", "what": {}, "due": 210, "state": "open", "at": 204, "tw": "hour", "place": "home_3"},
		{"by": 3, "to": 0, "kind": "come", "what": {}, "due": 210, "state": "open", "at": 204, "tw": "hour", "place": "home_0", "owner": 3},
	]:
		var rt := Story.active_thread(ro_me, ro_v, [{"id": 724, "kind": "contract", "tick": 58, "data": {"parties": [3, 0], "clauses": [hclause]}}], ro_names, DAY, {})
		check(rt["headline"] == "Meet Roellen at Roellen's home at 10:00 tomorrow", "home meeting: " + str(rt))
		seen_threads.append(rt)
	meet.append({"id": 1137, "kind": "breach", "tick": 115, "actor": 4, "data": {"contract": 723, "clause": 0, "to": 1,
		"owed": {}, "voids": 1}})
	var after := three.duplicate()
	after["tick"] = 116
	t = thread(me, after, meet, {})
	check(t["kind"] == "broken_word" and t["id"] == "broken_by:4", "the voided half still owed: " + str(t))

	# 11. Every thread has every key, a beat of 1 to 3, and words the font draws.
	for th in seen_threads:
		check(KEYS.all(func(k): return th.has(k)) and th.size() == KEYS.size(), "a thread's keys: " + str(th.keys()))
		check(th["kind"] in Story.KINDS, "an unknown kind: " + str(th["kind"]))
		check(int(th["beat"]) >= 1 and int(th["beat"]) <= 3, "a beat out of 1-3: " + str(th))
		check(th["headline"].length() <= 52 and th["headline"] != "" and th["beat_text"] != "", "a thread's words: " + str(th))
		check(drawable(th["headline"]) and drawable(th["beat_text"]), "a thread the font can't draw: " + str(th))
		check(th["done"] == (th["since"] >= 0), "since set off a settled thread: " + str(th))
		# a settled thread never heads its line with the stake as still standing (§3.8)
		if th["done"]:
			var head := str(th["headline"])
			check(head != "Out of food" and not head.begins_with("Short of ") and not head.ends_with(" is feverish")
					and not head.ends_with(" is waiting on you"), "a settled thread's headline says it still stands: " + line_of(th))

	if bad.is_empty():
		print("story thread: ok (%d threads; priority, beats, a thread in hand, settled for an hour, starters)" % seen_threads.size())
	else:
		for b in bad:
			printerr("FAIL: ", b)
	quit(0 if bad.is_empty() else 1)


func line_of(th: Dictionary) -> String:
	## The thread's one line as map_view._draw_story_thread draws it: "headline  ·  beat".
	var beat := str(th.get("beat_text", ""))
	return "%s  ·  %s" % [th["headline"], beat] if beat != "" else str(th["headline"])


func drawable(s: String) -> bool:
	for i in s.length():
		if s.unicode_at(i) > 127 and not FONT_HAS.contains(s[i]):
			return false
	return true
