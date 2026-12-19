# Inhabitant mode: a live world as one villager. Two looks over the same state:
# - the clean view (the default, joon 2026-12-07): the map fills the screen around your body, a line typed is
#   said to whoever stands nearest (or whoever it names), and the chat shows what was said. Its rules are
#   game_rules.gd; the panels below are built and kept hidden, so every line they would show is still followed.
# - the panels (--panels 1): what the server sent that villager, in words and buttons: the feed, the plan, who is
#   here, what can be done, the Talk box, the Trade panel. The AI playtest harness and the older tests read these.
# The rules of each piece are their own files (inhabit_ui.gd, plan_queue.gd, talk_box.gd, walk_keys.gd,
# offer_box.gd); this holds the state and the widgets. map_view.gd draws the map from this state, and writes
# map_rects and reach back as it draws.
extends "res://scripts/ctl.gd"

const Words := preload("res://scripts/inhabit_ui.gd")
const Plan := preload("res://scripts/plan_queue.gd")
const TalkBox := preload("res://scripts/talk_box.gd")
const Keys := preload("res://scripts/walk_keys.gd")
const Offer := preload("res://scripts/offer_box.gd")
const Promises := preload("res://scripts/promise_list.gd")
const Game := preload("res://scripts/game_rules.gd")
const Look := preload("res://scripts/game_look.gd")
const Card := preload("res://scripts/onboard_card.gd")
const Sfx := preload("res://scripts/sfx.gd")
const ConvoStage := preload("res://scripts/convo_stage.gd")
const Journal := preload("res://scripts/journal_ui.gd")
const VillageMap := preload("res://scripts/village_map.gd")
const Pockets := preload("res://scripts/pockets_bar.gd")
const Arc := preload("res://scripts/session_arc.gd")
const ClickNav := preload("res://scripts/click_nav.gd")
const GoodsTable := preload("res://scripts/goods_table.gd")
const StallUI := preload("res://scripts/stall_ui.gd")
const StoryThread := preload("res://scripts/story_thread.gd")
const LedgerCue := preload("res://scripts/ledger_cue.gd")
const WorkUI := preload("res://scripts/work_ui.gd")
const IntroVignette := preload("res://scripts/intro_vignette.gd")
const TaskDeck := preload("res://scripts/task_deck.gd")
const Almanac := preload("res://scripts/almanac.gd")
const DawnCard := preload("res://scripts/dawn_card.gd")
const NoticeBoard := preload("res://scripts/notice_board.gd")
const Chronicle := preload("res://scripts/chronicle.gd")

const SIDE_SPLIT := 0.6  # the share of the right column above "What you can do": you, your day and who is here
const WAIT_LINES := 2    # the line under "What you can do" keeps this many lines' height, whatever it says

var names := {}             # inhabitant: id -> name, from what the server sent (welcome, present, kin)
var roles := {}             # inhabitant: id -> role, from the welcome's people and the present list
var doing := {}             # inhabitant: what each villager here was last seen doing
var pending := {}           # inhabitant: the act sent and not yet resolved {id, label, tick, event?, step?}
var plan_q := []            # inhabitant: the player's own plan (readable-world C2), head first
var plan_state := ""        # the head step's state: "" (not sent), "wait", "hold" or "failed: WHY"
var plan_act := -1          # the act event of the head step, once acked
var plan_receipts := []     # receipts (and a seek's meet) so far that cite plan_act
var plan_sent := 0          # the view tick the head step was sent at
var plan_failed := 0        # the view tick the head step failed at (it is skipped a tick later)
var leaving := {}           # inhabitant: villager id -> the tick they answered you and walked away (pt11); off the Talk list that tick and the next two
var last_said := {}         # inhabitant: villager id -> the last line said to them, put back if it didn't reach them
var talk := TalkBox.new()   # inhabitant: whom the Talk box's line is for (aipt3: only the player's pick changes a pick)
var asked := {}             # inhabitant: villager id -> whether your last line to them asked for food (a chip, or it read so)
var heard_recent := []      # inhabitant: keys of the last overheard exchanges, so a word-for-word repeat isn't shown
var map_rects := {}         # inhabitant: place name -> its rect on screen, for clicks
var map_w := 420.0          # inhabitant: the map's column; the feed and panels take the rest (sized in _layout)
var side_w := 400.0         # inhabitant: the right-hand column (you, plan, here, actions, talk)
var zoom := 1.8             # inhabitant: map zoom (V4), wheel over the map; past 1 the map follows you
var bubbles := []           # inhabitant: words shown over their speaker (V3) {who, text, mine, born}
var say_once := ""          # --say TEXT (dev, screenshots): say it once to the first villager here, awake
var trade_once := false     # --trade 1 (dev, screenshots): open the Trade panel once on the first villager in reach
var walk_pos := Vector2.ZERO # inhabitant, walk-1: where your body is drawn while the keys walk it, in tiles
var walking := false         # the keys have the body: it is drawn at walk_pos, ahead of the engine's next tick
var walk_at := -99.0         # when the last walk was sent, in seconds
var _walk_start := Vector2i.ZERO  # tile where the current key-press started (for quick single-tile taps)
var _walk_dir := Vector2i.ZERO    # last direction held during the current walk
var _walk_stop = null             # target Vector2i while smoothly easing to rest after key release
var walk_place = ""          # the place the engine last said you walked into (null: the open), for the log line
var reach := -1              # the villager within reach of E, by where they are drawn
var e_items := []            # the E list while it is open: [{label, action, target}]
var e_head := ""             # the clean view: the list's heading while a deal's terms are being picked ("" otherwise)
var e_sofar := ""            # ... and, over it, what is picked already
var deal := {}               # ... and the deal so far: {to, shape, due, a, b} (game_rules.deal_menu)
var deal_tick := -1          # ... and the view tick its pick on the list was made for: the list follows the clock
var deal_once := false       # --deal 1 (dev, screenshots): open the deal list once on whoever would hear you
var deal_loan := false       # --deal loan: ... on a loan's time step, where "later" shows (a world with promises)
var halts := {}              # villager id -> the tick they walk on: those who stopped for you (a `halt` event)
var got_past := false        # an act of yours went through since your last one that failed: its "could not" is old news
var row_order := []          # hold-2: the people rows of "What you can do" and the Things buttons, in an order that doesn't jump
var act_rows := []           # the actions that name nobody, each in a row of its own that never moves (Keys.slots)
var row_slots := {}          # C1: villager id -> the actions in their row, each in a slot that doesn't move under the pointer
var menu_hover := false      # C1: the pointer is on "What you can do": nothing there moves or goes until it leaves
var thing_slots := []        # C1: the Things buttons, by [action, target, thing], in slots that don't move under the pointer
var thing_seen := {}         # their labels, kept while a slot is held after the thing went
var hover_forced := -1       # tests only (test_gives_live.gd): 0 or 1 stands for where the pointer is
var armed := {}              # C3: the give pressed once, {action, target, thing, at}, sent by a second press
var here_at := Vector2i.ZERO # the tile "Here with you" last counted steps from, while someone waits for you
var talk_order := []         # hold-2: the Talk box's list, likewise
var goods_pin := []          # hold-2: the last changes to what you carry, each a line, pinned above the feed
var goods_seen := {}         # hold-2: what the last view said you carry (food, coin, things), to catch a change no line told
var goods_told := 0          # hold-2: goods lines pinned since the last view was checked
var walk_no := ""            # hold-2: why the engine last refused your walk, said once until a step goes through
var kinds := {}              # deal-1: thing id -> its kind, from every view, so a line can name a thing that moved
var trade_to := -1           # deal-1: whom the Trade panel is open on, or -1 (closed)
var trade_n := {"give": {}, "want": {}}  # the counts picked on each side, by name (food, coin, a thing's kind)
var trade_spin := {"give": {}, "want": {}}  # each side's count boxes, by name
var offer_out := {}          # villager id -> true while an offer of yours waits on their answer
var trade_later := {"give": {}, "want": {}}  # contract-1: the counts promised for later on each side (food, coin)
var trade_later_spin := {"give": {}, "want": {}}  # their count boxes
var trade_dues := []         # the due times the Trade panel offers now, soonest first (ticks)
var promises := {}           # contract-1: the contracts you are part of, followed from events (promise_list.gd)
var promises_at := 0         # how many of the client's seen events that list has taken in
var promises_soon := {}      # contract-1b: the clauses already said to be due soon (promise_list.due_soon)
var _menu_key := ""
var _caught_up := false
var _talk_key := ""
var talk_to := -1            # whom the Talk box's line goes to now, or -1
var game := true             # the clean view (the default); --panels 1 shows the panels instead
var near_to := -1            # clean view: the nearest villager who can hear you, whom a line goes to by default
var near_passer := -1        # clean view: the nearest villager walking by that you can call out to
var aim_now := {}            # clean view: whom the line in the chat box would go to now (game_rules.aim)
var chat_lines := []         # clean view: the chat's lines, oldest first
var last_tick_evs := []      # P2-A: the events of the tick that last ran, which a rest's end (sent after it) is about
var chat_at := -99.0         # when the chat last got a line, in seconds: it fades a while after
var chat_open := false       # the chat line is open and takes the keys
var glide := Vector2.ZERO    # clean view: where your body is drawn when the keys don't have it, catching up with the engine's tile
var glide_set := false
var floaters := []           # clean view: what you just got or gave, rising off your body: {text, good, born}
var goods_at := {}           # clean view: "food" / "coin" -> [when its count last changed, in seconds, +1 or -1]
var brief_on := false        # clean view: the arrival card (onboard_card.gd) is shown in this launch at all
var brief_open := false      # ... it is on the screen now (H shows or hides it; walking, talking or E puts it away)
var brief_at := -99.0        # ... when it last opened or closed, in seconds, for its ease
var brief_lines := []        # ... its lines [text, colour, bold], from the last view
var brief_cues := []         # ... and the keys under it
var brief_ver := 0           # ... bumped whenever brief_lines rebuilds (for map_view paragraph cache)
var brief_shown := false     # ... it has opened once this session (on its own once the backlog is in, or by H)
var brief_dismissed := false # ... the player put it away with H: nothing opens it again on its own this session
var _fed := {}               # event id -> true: the events _feed has taken in this session (a backlog chunk or a
                             # tick never feeds one twice)
var _welcome_n := 0          # welcomes so far on this controller: a catch-up timer from an earlier one does nothing
var _shown_listener := -1    # the listener last drawn into the arrival card / story thread
# Lane 4 slice C, the clean view only (none of these exist with --panels 1): the sounds, the conversation stage, the
# journal, the village map, the pockets strip, the session's beginning and end, and click-to-walk
var sfx = null
var convo = null
var journal = null
var vmap = null
var pockets = null
var arc = null
var nav = null
var goods_tbl = GoodsTable.new()  # economy-1: the welcome's goods (goods_table.gd); empty in a world without goods
var source_tbl := {}         # make-work-real: welcome.world.sources by kind
var hover_id := -1           # the villager under the pointer (map_view rings their feet), or -1
# Lane 7 slice B: the goods stall's page, whether this world's goods have one, what the pointer is over, and
# --stall 1 (dev, screenshots): open the page once the body stands at the market
var stall = null
var has_goods_stall := false
var hover := {}              # {kind, id, label, pos}: what is under the pointer and what a click there would do
var stall_once := false
var convo_once := false     # --convo 1 (dev, screenshots): open the conversation stage once on the nearest hearer
var words_only := false     # --words-only 1: hide person-directed action buttons (stage chips, E person items, pockets hand-over)
var _stall_walk := -99       # the view tick a click's walk reached the goods stall: its page opens with the market's view
var _source_walk := {}       # {"id": sid, "tick": tick} when a click's walk reached a source before the confirming view landed
var emotes := {}             # id -> an emote over their head for a moment (map_view._draw_emotes)
# Lane 9 slice C: who spoke to you first, so Enter turns to them; whom you have talked with; and the story thread's
# now (story_thread.gd fills it; {} until then)
const UNPROMPTED_S := 12.0   # Enter opens on whoever addressed you unprompted, for this long after
var unprompted_by := -1      # the villager who last spoke to you without your line waiting on them, or -1
var unprompted_at := -99.0   # ... when, in seconds
var thread_now := {}
var talked_to := {}          # id -> true: you said a line to them, or they answered you (today: a new day starts it anew)
var _talked_day := -1        # the village day talked_to is for
const REPLY_WAIT_S := 25.0   # a line of yours waits this long on its answer at most (a slow mind takes 3 to 16 s)
var awaiting_reply := {}     # id -> when your line to them went, in seconds, until they answer, it is lost, or they go
var ledger_cue := {}         # P2: quiet plate-less ledger confirmation {text, tone, born}
var orient_at := -99.0       # first-minute orientation pulse: set once on arrival / arrival card close
var npc_pairs := {}          # speaker_id -> {with: listener_id, at: wall_s} for overheard NPC-to-NPC facing
var journal_unread := false  # subtle pip on J keycap when a new promise/breach/settle lands while journal is closed
var intro = null
var intro_on := false
var deck = null
var _last_work_pct := -1
var _last_work_src := -1
var _wanted_sounds: Array = []  # P0-4b: the sounds a batch asked for this frame; the loudest by Sfx.RANK plays
var _sound_queued := false       # its one deferred _flush_sound is on its way
var _emote_until := {}
var _step_tile := Vector2i(1 << 30, 0)
# Aorangi Wave B (03-client-ux-spec.md §2): what the client keeps across a session's days, read off what it was sent.
# The optional E156 fields (welcome.world.year and .tithe; view.chest or .civic, .tithe, .standing) are read only
# where they are sent: an E155 world shows none of it, and nothing is guessed in their place.
var dawn = null              # the dawn card (dawn_card.gd), in the deck's slot
var board = null             # the notice board's page at the plaza (notice_board.gd), in the stall page's slot
var tasks_by_day := {}       # village day -> the titles of the deck's tasks completed that day (the dawn card, the chronicle)
var purse := {}              # view tick -> view.coin, from every view this session (the chronicle's purse readings)
var chest_read := {}         # the chest's last reading at the plaza, {chest, tick}: the Journal says it elsewhere
var signs_seen := []         # view.standing's signs as each first came into view (the chronicle's households' signs)
var _sign_ids := {}          # ... by event id
var _dawn_prices := {}       # the stall's prices at the last dawn (or the first view that had them): what a card says moved
var _intro_held := false     # the vignette's populate waited on the menu or the recap: it comes as the menu goes
var _market_nudged := false  # Engine 157 (C-EI): E led with "Sell your spare food (N)" this market visit (once a visit)


func setup(args: Dictionary) -> void:
	client.scope = "inhabitant"
	client.agent = int(args["inhabit"])
	client.ticked.connect(_on_inhabit_tick)
	client.early.connect(_on_early)
	client.welcomed.connect(_on_inhabit_welcome)
	client.events_received.connect(_on_events)
	client.heard.connect(_on_heard)
	client.rest_changed.connect(_on_rest)
	client.rest_refused.connect(_on_rest_refused)
	_build_inhabit_ui()
	if game:
		_build_game_ui()
		zoom = 1.0  # the clean view's own scale (game_rules.VIEW_TILES); the wheel moves it a little
	for k in ["family", "fire", "play", "menu_scroll", "slider", "clock"]:  # divine verbs and controls aren't an inhabitant's
		ui[k].visible = false
	say_once = str(args.get("say", ""))
	trade_once = args.has("trade")
	deal_once = args.has("deal")
	deal_loan = str(args.get("deal", "")) == "loan"
	stall_once = args.has("stall")
	convo_once = args.has("convo")
	words_only = str(args.get("words-only", "0")).to_lower() in ["1", "true", "yes"]
	brief_on = Card.enabled(args, OS.has_feature("web"), game)
	var intro_args := IntroVignette.flags(OS.get_cmdline_user_args())
	intro_args.merge(IntroVignette.flags(args), true)
	intro_on = IntroVignette.enabled(intro_args, OS.has_feature("web"), game)
	if game:
		_build_slice_c(args)


func _build_slice_c(args: Dictionary) -> void:
	## Lane 4 slice C over the clean view: built here, on the same layer as the chat, with this controller to read.
	sfx = Sfx.new()
	add_child(sfx)
	if str(args.get("sfx", "1")) == "0":
		sfx.set("_muted", true)  # --sfx 0 / ?sfx=0: silent for this launch, the saved setting left as it was
	nav = ClickNav.new()
	var layer: CanvasLayer = ui["layer"]
	convo = ConvoStage.new()
	convo.ctl = self
	convo.starter_provider = _starters_for
	convo.build()
	layer.add_child(convo)
	layer.move_child(convo, ui["chat"].get_index())  # under the chat line, which moves into its foot
	ui["talk_line"].gui_input.connect(_talk_line_key)  # its starters' keys while the line is empty
	pockets = Pockets.new()
	pockets.ctl = self
	pockets.build()
	layer.add_child(pockets)
	journal = Journal.new()
	journal.ctl = self
	journal.build()
	journal.visibility_changed.connect(func():
		if _intro_held and not (journal != null and journal.visible) and not (vmap != null and vmap.visible) and not _modal():
			_on_menu_closed())
	layer.add_child(journal)
	stall = StallUI.new()
	stall.ctl = self
	stall.build()
	stall.sell_food.connect(_sell_food)  # Engine 157 (C-EI): the page's food row, sent here as a good's buy is
	layer.add_child(stall)
	layer.move_child(stall, convo.get_index())  # with the stage, under the chat line
	sfx.ground_at = _ground_here
	sfx.hour_at = func() -> float:
		return -1.0 if client.view.is_empty() else fmod(client.display_tick(), float(client.ticks_per_day())) * 24.0 / client.ticks_per_day()
	vmap = VillageMap.new()
	vmap.ctl = self
	vmap.build()
	vmap.visibility_changed.connect(func():
		if _intro_held and not (journal != null and journal.visible) and not (vmap != null and vmap.visible) and not _modal():
			_on_menu_closed())
	layer.add_child(vmap)
	arc = Arc.new()
	arc.ctl = self
	arc.beat_on = Arc.beat_enabled(args, game) and not intro_on
	arc.build()
	arc.menu_closed.connect(_on_menu_closed)
	layer.add_child(arc)
	deck = TaskDeck.new()
	deck.build()
	deck.visible = false
	deck.task_completed.connect(_on_task_completed)
	deck.focus_requested.connect(_on_task_focus)
	layer.add_child(deck)
	# Aorangi Wave B: the dawn card in the deck's slot (the deck hides while it is up), under the journal, the map and
	# the menu; the notice board's page in the stall page's slot, likewise
	dawn = DawnCard.new()
	dawn.sfx = sfx
	dawn.build()
	dawn.opened.connect(func(_day): _sync_deck_visibility())
	dawn.closed.connect(func(_day, _why): _sync_deck_visibility())
	layer.add_child(dawn)
	layer.move_child(dawn, journal.get_index())
	board = NoticeBoard.new()
	board.sfx = sfx
	# Wave E C-EI: the board and the conversation stage are one at a time (convo_stage.open puts the board away,
	# _read_board the stage), so the board's keys 1 to 4 never take the stage's starters 1 to 3
	board.digit_keys = true
	board.build()
	board.give.connect(_give_chest)  # Engine 157: a give chip or its key, sent here (the board sends nothing)
	layer.add_child(board)
	layer.move_child(board, stall.get_index() + 1)
	for s in [board.opened, board.closed, stall.visibility_changed]:  # hold/wake dawn before updating deck visibility
		s.connect(_sync_right_column)
	client.sent.connect(_on_sent)
	intro = IntroVignette.new()
	intro.build()
	intro.dismissed.connect(_on_intro_dismissed)
	layer.add_child(intro)
	client.failed.connect(func(_r):
		awaiting_reply.clear()
		_stall_walk = -99
		_source_walk = {}
		if _welcome_n > 0:
			intro_on = false  # P0-2: a drop is no arrival, so no late welcome fills the vignette over the recap (a
			# failure before any welcome, as a test harness's dead socket gives, leaves the arrival to come)
		if intro != null:
			intro.close_now()
		if dawn != null:
			dawn.close_now()
		if board != null:
			board.close()
		arc.show_recap(true)
		_sync_deck_visibility())
	var map = get_parent().get("map") if get_parent() != null else null
	if map != null:  # a meeting near in time, somewhere else: a chevron at the screen's edge toward it
		map.overlays.append(func(ci):
			var now := int(client.view.get("tick", 0))
			VillageMap.draw_edge_hint(ci, ci.get_viewport_rect().size, ci.frame, me_tiles(), str(client.view.get("place", "")),
					VillageMap.meeting_pins(promises, client.places, now), now))
		map.overlays.append(func(ci):  # slice B: and its place pulses on the ground as its hour comes near
			var now := int(client.view.get("tick", 0))
			VillageMap.draw_place_pulse(ci, ci.frame, VillageMap.meeting_pins(promises, client.places, now),
					str(client.view.get("place", "")), now, Time.get_ticks_msec() / 1000.0))
		map.props.append(func(v, places, things, to_screen, k, screen):  # slice B: the goods stall's crates of wares
			return StallUI.props(v, places, things, to_screen, k, screen) if has_goods_stall else [])
		map.overlays.append(func(ci):  # P2-A: while the night passes the map dims and says so, under the HUD's clock
			if rest_shade() > 0.0:
				var sz: Vector2 = ci.get_viewport_rect().size
				ci.draw_rect(Rect2(Vector2.ZERO, sz), Color(0, 0, 0, rest_shade()))
				Look.tag(ci, Vector2(sz.x / 2.0, sz.y * 0.4), rest_line(), Look.FS, Look.TEXT))


func _ground_here() -> String:
	## Slice C's footsteps: the ground under your body, from the welcome's map. Cobbles at the plaza and the market,
	## dirt in a yard or the workshop's, grass in the field, the woods and the open meadow.
	var me := Keys.tile(me_tiles())
	for name in client.places:
		var r: Array = client.places[name]["rect"]
		if Rect2i(int(r[0]), int(r[1]), int(r[2]), int(r[3])).has_point(me):
			if name in ["plaza", "market"]:
				return "stone"
			if name in ["field", "woods"]:
				return "grass"
			return "dirt"
	return "grass"


func layout(width: float) -> void:
	## The columns as shares of the (scaled) window, so the panels fit at any scale: the map a third, the right
	## column about a third with room for its buttons, the feed the rest.
	if game:  # the map is the screen; the chat keeps to its lower left
		map_w = width
		if convo != null and convo.visible:
			convo.relayout()  # the chat line is in the stage's foot; it goes back as the stage closes
		elif ui.has("chat"):
			ui["chat"].offset_right = clampf(width * 0.45, 320.0, 620.0)
		return
	map_w = clampf(width * 0.32, 280.0, 560.0)
	side_w = clampf(width * 0.33, 330.0, 520.0)
	if ui.has("side"):
		ui["side"].offset_left = -side_w
		ui["feed_box"].offset_left = map_w + 12
		ui["feed_box"].offset_right = -(side_w + 16)


func process(delta: float) -> void:
	client.poll()
	if not awaiting_reply.is_empty():
		awaiting_reply = prune_awaiting(awaiting_reply, Time.get_ticks_msec() / 1000.0, hearers(), REPLY_WAIT_S)
	if game:
		if ui.has("chat"):
			_walk_keys(delta)
			_glide(delta)
			if unprompted_by >= 0 and Time.get_ticks_msec() / 1000.0 - unprompted_at >= UNPROMPTED_S:
				unprompted_by = -1  # they spoke to you a while ago: Enter is the nearest's again
			_aim()
			_sync_listener_ui()
			_deck_dodge()
			_sync_deck_visibility()
			_chat_draw()
			_emotes_age()
		return
	if ui.has("wait"):
		ui["wait"].text = _wait_text()
		# two lines' height, whatever it says (measured here: the font isn't known yet when the label is built)
		var two: float = WAIT_LINES * (ui["wait"].get_line_height() + ui["wait"].get_theme_constant("line_spacing"))
		if ui["wait"].custom_minimum_size.y != two:
			ui["wait"].custom_minimum_size.y = two
		_walk_keys(delta)
		_hold_menu()
		# someone stopped for you: the steps to them are counted from where your body is drawn, as you walk
		if not client.view.is_empty() and Keys.tile(me_tiles()) != here_at and not Words.waiting(client.view, halts).is_empty():
			here_at = Keys.tile(me_tiles())
			ui["here"].text = Words.here(client.view, doing, halts, names, client.ticks_per_day(), here_at)


func _hold_menu() -> void:
	## C1: while the pointer is on "What you can do", its rows and buttons hold their places (Keys.held); once it
	## leaves, the list closes up. C3: an armed give that wasn't pressed again in time goes back to plain.
	var scroll: Control = ui["acts_scroll"]
	var on := scroll.is_visible_in_tree() and scroll.get_global_rect().has_point(scroll.get_global_mouse_position()) \
			if hover_forced < 0 else hover_forced == 1
	var lapsed := not armed.is_empty() and Time.get_ticks_msec() - int(armed["at"]) > Words.CONFIRM_MS
	if lapsed:
		armed = {}
	if on != menu_hover or lapsed:
		menu_hover = on
		if not client.view.is_empty():
			_rebuild_menu()


func _panel(parent: Control, title: String, expand := false) -> RichTextLabel:
	var head := Label.new()
	head.text = title
	head.add_theme_color_override("font_color", Color(0.65, 0.75, 0.9))
	parent.add_child(head)
	var body := RichTextLabel.new()
	body.bbcode_enabled = true
	body.fit_content = not expand
	body.scroll_active = expand
	if expand:
		body.size_flags_vertical = Control.SIZE_EXPAND_FILL
		body.scroll_following = true
	parent.add_child(body)
	return body


func _build_inhabit_ui() -> void:
	## Inhabitant mode: you, who's here and your buttons on the right; what happened, your plan and talk in the middle.
	# relay playtest (fault A: two food buys nobody meant): "What you can do" began wherever the panels above it
	# ended, so its buttons moved under the pointer as You, the plan or an ask grew by a line. The column is now
	# two parts of fixed size. The upper one scrolls if it overflows; the buttons below it start where they start.
	var column := Control.new()
	column.set_anchors_and_offsets_preset(Control.PRESET_RIGHT_WIDE)
	column.offset_left = -side_w
	column.offset_right = -8
	column.offset_top = 8
	column.offset_bottom = -12
	ui["layer"].add_child(column)
	ui["side"] = column
	var upper := ScrollContainer.new()
	upper.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	upper.anchor_bottom = SIDE_SPLIT
	upper.offset_bottom = -4
	upper.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	column.add_child(upper)
	var side := VBoxContainer.new()
	side.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	side.size_flags_vertical = Control.SIZE_EXPAND_FILL
	upper.add_child(side)
	var lower := VBoxContainer.new()
	lower.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	lower.anchor_top = SIDE_SPLIT
	column.add_child(lower)
	ui["lower"] = lower
	# P-pass: at a larger text size the right column had no room left for its action buttons. What you did and
	# heard, your own plan and the Talk box now share the middle column; the right one keeps you, who's here and
	# what you can do.
	var feed_box := VBoxContainer.new()
	feed_box.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	feed_box.offset_left = map_w + 12  # the map takes the left column
	feed_box.offset_right = -(side_w + 16)
	feed_box.offset_top = 8
	feed_box.offset_bottom = -12
	ui["layer"].add_child(feed_box)
	ui["feed_box"] = feed_box
	# hold-2 (the AI playtest lost an accepted offer and a gift in the scrolling feed): every change to what you
	# carry gets one green line here, in a fixed spot above the feed, built from the engine's own events
	ui["goods"] = _panel(feed_box, "What you carry: last changes")
	ui["goods"].text = "[color=#8a93a6]Nothing has changed hands yet.[/color]"
	# contract-1: what you owe and are owed, in a fixed spot, shown while any promise of yours stands
	ui["promises"] = _panel(feed_box, "Promises")
	ui["promises_head"] = feed_box.get_child(feed_box.get_child_count() - 2)
	ui["promises"].visible = false
	ui["promises_head"].visible = false
	ui["feed"] = _panel(feed_box, "What's happening", true)
	ui["feed"].size_flags_stretch_ratio = 1.3
	# aipt1 (fix 1): a yes/no ask waits on you for a few ticks, then your habits answer. It sat among 25 action rows
	# and was missed; it now comes first, above everything, with its own buttons.
	var asked := RichTextLabel.new()
	asked.bbcode_enabled = true
	asked.fit_content = true
	side.add_child(asked)
	ui["asked"] = asked
	var answers := VBoxContainer.new()
	side.add_child(answers)
	ui["answers"] = answers
	ui["you"] = _panel(side, "You")
	ui["plan"] = _panel(side, "Today's plan")
	ui["here"] = _panel(side, "Here with you")
	# A crowded place (25+ people) ran the list off the window and pushed the actions and the Talk box out of view
	# (AI-playtester find, 2026-11-16): the list now scrolls in a capped box.
	ui["here"].fit_content = false
	ui["here"].scroll_active = true
	ui["here"].custom_minimum_size = Vector2(0, 110)
	ui["here"].size_flags_vertical = Control.SIZE_EXPAND_FILL  # it takes what the upper part has left
	ui["myplan"] = _panel(feed_box, "Your plan")
	var ctl := HFlowContainer.new()
	feed_box.add_child(ctl)
	ui["plan_parts"] = [feed_box.get_child(feed_box.get_child_count() - 3), ui["myplan"], ctl]  # head, lines, buttons
	var ahead := CheckButton.new()
	ahead.text = "Plan ahead"
	ahead.tooltip_text = "On: actions and places you press line up in your plan instead of happening now."
	ahead.toggled.connect(func(on): _menu_key = ""; _refresh_inhabit())
	ctl.add_child(ahead)
	ui["ahead"] = ahead
	for k in ["Next", "Retry", "Clear"]:
		var b := Button.new()
		b.text = k
		b.pressed.connect(_plan_button.bind(k))
		ctl.add_child(b)
		ui["plan_" + k.to_lower()] = b
	var head := Label.new()
	head.text = "What you can do"
	head.add_theme_color_override("font_color", Color(0.65, 0.75, 0.9))
	lower.add_child(head)
	var wait := Label.new()
	wait.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	wait.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS  # a fixed height (set in process): a longer line never pushes the buttons down
	lower.add_child(wait)
	ui["wait"] = wait
	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	lower.add_child(scroll)
	ui["acts_scroll"] = scroll
	var menu := VBoxContainer.new()
	menu.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(menu)
	ui["menu"] = menu
	# say-1: talk to someone here in your own words; their mind answers on the next tick.
	ui["said"] = _panel(feed_box, "Said near you", true)  # readable-world C3: talk you can hear, in words
	ui["said"].append_text("[color=#8a93a6]Conversations near you, and what people say to you, show up here.[/color]\n")
	# deal-1: the Trade panel. A villager's "offer a trade" button (or the E list) opens it on them; you pick
	# what you give and what you want, and Offer sends both sides. The engine settles it and they answer in words.
	var trade := VBoxContainer.new()
	trade.visible = false
	feed_box.add_child(trade)
	ui["trade"] = trade
	var trade_head := HBoxContainer.new()
	trade.add_child(trade_head)
	var trade_name := Label.new()
	trade_name.add_theme_color_override("font_color", Color(0.65, 0.75, 0.9))
	trade_name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	trade_name.clip_text = true  # a long name gives way to the buttons beside it, never widens the column
	trade_head.add_child(trade_name)
	ui["trade_name"] = trade_name
	# contract-1: the later row stays folded until asked for, so the feed under an open panel keeps its room
	var trade_later_on := CheckButton.new()
	trade_later_on.text = "Later"
	trade_later_on.tooltip_text = "Add a promise: what each of you hands over later, and by when"
	trade_later_on.visible = false
	trade_later_on.toggled.connect(func(_on): _refresh_trade())
	trade_head.add_child(trade_later_on)
	ui["trade_later_on"] = trade_later_on
	var trade_close := Button.new()
	trade_close.text = "Close"
	trade_close.pressed.connect(_trade_open.bind(-1))
	trade_head.add_child(trade_close)
	for k in ["give", "want"]:
		var r := HFlowContainer.new()
		trade.add_child(r)
		ui["trade_" + k] = r
	# contract-1: what each of you hands over later, and by when. The engine holds it as a promise once they say
	# yes. One row that wraps.
	var trade_later_box := HFlowContainer.new()
	trade_later_box.visible = false
	trade.add_child(trade_later_box)
	ui["trade_later"] = trade_later_box
	for k in ["give", "want"]:
		var lead := Label.new()
		lead.text = "Later, you give:" if k == "give" else "and want:"
		trade_later_box.add_child(lead)
		for n in Promises.COUNTS:
			var sp := SpinBox.new()
			sp.max_value = int(Promises.MAX[n])
			sp.suffix = n
			sp.get_line_edit().expand_to_text_length = true
			sp.select_all_on_focus = true
			sp.value_changed.connect(func(x):
				trade_later[k][n] = int(x)
				_refresh_trade())
			sp.get_line_edit().text_submitted.connect(func(_t): sp.get_line_edit().release_focus())
			trade_later_box.add_child(sp)
			trade_later_spin[k][n] = sp
	var trade_due := OptionButton.new()
	trade_due.item_selected.connect(func(_i): _refresh_trade())
	trade_later_box.add_child(trade_due)
	ui["trade_due"] = trade_due
	var trade_foot := HBoxContainer.new()
	trade.add_child(trade_foot)
	var trade_note := Label.new()
	trade_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	trade_note.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	trade_foot.add_child(trade_note)
	ui["trade_note"] = trade_note
	var trade_send := Button.new()
	trade_send.text = "Offer"
	trade_send.pressed.connect(_trade_send)
	trade_foot.add_child(trade_send)
	ui["trade_send"] = trade_send
	var talk_head := Label.new()
	talk_head.text = "Talk"
	talk_head.add_theme_color_override("font_color", Color(0.65, 0.75, 0.9))
	feed_box.add_child(talk_head)
	var row := HBoxContainer.new()
	feed_box.add_child(row)
	var who := OptionButton.new()
	who.custom_minimum_size = Vector2(120, 0)
	who.clip_text = true
	who.item_selected.connect(func(i):
		talk.pick(who.get_item_id(i))
		_refresh_talk())
	# aipt3: the list is left alone while it is open (a rebuild under the click sent lines to the wrong villager);
	# it catches up as it closes.
	who.get_popup().popup_hide.connect(func(): _refresh_talk.call_deferred())
	row.add_child(who)
	ui["talk_who"] = who
	var line := LineEdit.new()
	line.max_length = 140
	line.placeholder_text = "Say something..."
	line.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	line.text_submitted.connect(func(_t): _say())
	line.text_changed.connect(func(_t):
		line.select_all_on_focus = false  # a typed edit keeps the box's text
		_ask_hint())
	row.add_child(line)
	ui["talk_line"] = line
	var say := Button.new()
	say.text = "Say"
	say.pressed.connect(_say)
	row.add_child(say)
	ui["talk_say"] = say
	# talk-1: a chip says what the line asks for; the villager answers yes or no, and a yes moves the food. Just
	# talk (the default) asks nothing, whatever the words say.
	# Its own row above the Talk row, so the line keeps its width and its place at the bottom (the aiplay smoke
	# clicks it there).
	var chips := HBoxContainer.new()
	var ask_label := Label.new()
	ask_label.text = "Ask for:"
	ask_label.add_theme_color_override("font_color", Color(0.65, 0.75, 0.9))
	chips.add_child(ask_label)
	var chip := OptionButton.new()
	chip.add_item("Nothing, just talk", 0)
	chip.add_item("Ask for food", 1)
	chip.add_item("Buy food", 2)
	chip.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	chip.tooltip_text = "What your line asks for. They answer yes or no; a yes hands the food over."
	chips.add_child(chip)
	feed_box.add_child(chips)
	feed_box.move_child(chips, row.get_index())
	ui["talk_chip"] = chip
	chip.item_selected.connect(func(_i): _ask_hint())
	var hint := Label.new()  # the chip hint: shown only while a typed line reads like an ask and no chip is picked
	hint.add_theme_color_override("font_color", Color(0.95, 0.8, 0.45))
	hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	hint.visible = false
	feed_box.add_child(hint)
	feed_box.move_child(hint, row.get_index())
	ui["talk_hint"] = hint
	# aipt3: whom Say sends to, or why it can't and that the line is kept. Always one line high, so the Talk row
	# under it doesn't move when it changes (a click meant for the list once hit "Plan ahead").
	var note := Label.new()
	note.add_theme_color_override("font_color", Color(0.65, 0.75, 0.9))
	note.clip_text = true
	note.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	feed_box.add_child(note)
	feed_box.move_child(note, row.get_index())
	ui["talk_note"] = note


func _build_game_ui() -> void:
	## The clean view: the panels are kept and hidden, and over the map sit a chat that fades when nothing is said
	## and a line to type in, which Enter opens. The line is the Talk box's own, so a line that wasn't heard comes
	## back to it as before.
	ui["side"].visible = false
	ui["feed_box"].visible = false
	var chat := VBoxContainer.new()
	chat.set_anchors_and_offsets_preset(Control.PRESET_LEFT_WIDE)
	chat.offset_left = 12
	chat.offset_right = 520
	chat.offset_top = 120
	chat.alignment = BoxContainer.ALIGNMENT_END
	chat.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui["layer"].add_child(chat)
	ui["chat"] = chat
	chat.offset_bottom = -50  # above the keys' plate
	chat.add_theme_constant_override("separation", 6)
	var back := PanelContainer.new()  # a plate under the lines (game_look.gd): they read over grass, cobbles and the night
	var bsb := Look.plate_box()
	bsb.set_content_margin_all(10)
	back.add_theme_stylebox_override("panel", bsb)
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	chat.add_child(back)
	ui["chat_back"] = back
	var log := RichTextLabel.new()
	log.bbcode_enabled = true
	log.fit_content = true
	log.scroll_active = false
	log.mouse_filter = Control.MOUSE_FILTER_IGNORE
	log.add_theme_color_override("default_color", Look.TEXT)
	log.add_theme_font_size_override("normal_font_size", Look.FS)
	log.add_theme_font_size_override("bold_font_size", Look.FS)
	log.add_theme_font_override("bold_font", Look.bold())
	log.add_theme_constant_override("line_separation", 3)
	back.add_child(log)
	ui["chat_log"] = log
	var row := PanelContainer.new()  # the line you type: twilight slate with a pale-gold rim, whom it goes to named on it
	var sb := Look.plate_box(Color(Look.DOCK_BRACKET, 0.85))
	sb.bg_color.a = 0.94
	sb.set_border_width_all(1)
	sb.content_margin_left = 12
	sb.content_margin_right = 8
	sb.content_margin_top = 5
	sb.content_margin_bottom = 5
	row.add_theme_stylebox_override("panel", sb)
	row.visible = false
	chat.add_child(row)
	ui["chat_row"] = row
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 6)
	row.add_child(h)
	var to := Label.new()
	to.add_theme_color_override("font_color", Look.YOU)
	to.add_theme_font_override("font", Look.bold())
	to.add_theme_font_size_override("font_size", Look.FS)
	h.add_child(to)
	ui["chat_to"] = to
	var line: LineEdit = ui["talk_line"]
	line.get_parent().remove_child(line)
	line.placeholder_text = "say something"
	for st in ["normal", "focus", "read_only"]:  # no box of its own inside the plate
		line.add_theme_stylebox_override(st, StyleBoxEmpty.new())
	line.add_theme_color_override("font_color", Look.TEXT)
	line.add_theme_color_override("font_placeholder_color", Color(Look.MUTED, 0.7))
	line.add_theme_color_override("caret_color", Look.YOU)
	line.add_theme_font_size_override("font_size", Look.FS)
	h.add_child(line)
	line.focus_exited.connect(func():
		chat_open = false
		row.visible = false)


static func enter_target(near_to: int, unprompted_by: int, unprompted_age_s: float, hearers: Array) -> int:
	## Whom Enter opens the stage on: whoever just spoke to you unprompted (for UNPROMPTED_S, while they can hear
	## you), else the nearest who can hear you, else nobody (-1).
	if unprompted_by >= 0 and unprompted_age_s < UNPROMPTED_S and hearers.has(unprompted_by):
		return unprompted_by
	if hearers.has(near_to):
		return near_to
	return -1


func _chat_show() -> void:
	## Enter or T: the chat line opens and takes the keys; Esc or a sent line gives them back to your feet. With
	## someone in earshot, on the conversation stage with them (convo_stage.gd), which opens the line itself: whoever
	## just spoke to you first, else the nearest.
	if convo != null and not client.view.is_empty():
		var t := listener()
		if t >= 0:
			convo.open(t, true)
			return
	_chat_focus()


func _chat_focus() -> void:
	if brief_open:
		_brief_set(false)
	chat_open = true
	ui["chat_row"].visible = true
	ui["talk_line"].grab_focus()
	ui["talk_line"].caret_column = str(ui["talk_line"].text).length()


func _chat_add(line: String) -> void:
	if line == "":
		return
	chat_lines.append(Look.chat_line(line))  # in the kit's colours, whatever colours the feed gave it
	if chat_lines.size() > 60:
		chat_lines.pop_front()
	chat_at = Time.get_ticks_msec() / 1000.0


func _chat_note(text: String, colour := Look.MUTED) -> void:
	## A line of the client's own in the chat (and the hidden feed): why a line wasn't said, what a first press would give.
	_append(ui["feed"], "[color=#%s]%s[/color]\n" % [colour.to_html(false), text])
	_chat_add("[color=#%s]%s[/color]" % [colour.to_html(false), text])


func _chat_draw() -> void:
	## The chat's last lines; all of the recent ones while the line is open. It fades out 12 seconds after its
	## last line, and comes back with the next one or with Enter.
	var log: RichTextLabel = ui["chat_log"]
	var text := "\n".join(chat_lines.slice(-(12 if chat_open else 6)))
	if log.text != text:
		log.text = text
	var idle := Time.get_ticks_msec() / 1000.0 - chat_at
	ui["chat_back"].modulate.a = 0.0 if text == "" else (1.0 if chat_open else clampf((14.0 - idle) / 2.0, 0.0, 1.0))
	if chat_open:
		ui["chat_to"].text = "Waiting to be heard\u2026" if pending.has("say_to") else Game.aim_label(aim_now, names)
		ui["chat_to"].add_theme_color_override("font_color", Look.YOU if str(aim_now.get("how", "")) != "" or pending.has("say_to") else Look.BAD)


func brief_toggle() -> void:
	## H or ?: the arrival card again, or away. Put away by H, nothing brings it back on its own (a late backlog
	## chunk, the catch-up, a tick): only H again.
	if brief_open:
		brief_dismissed = true
	_brief_set(not brief_open)


func _brief_set(open: bool) -> void:
	if open:
		brief_shown = true
	if brief_open != open:
		brief_open = open
		brief_at = Time.get_ticks_msec() / 1000.0
		if not open and orient_at < 0.0:
			orient_at = brief_at  # first time the arrival card closes: pulse the thread's compass briefly
		_sync_deck_visibility()


func pin_place(place_id: String, who_name: String) -> void:
	## Journal People tab: show where this body last saw `who_name` on the village map (body's own memory only).
	if place_id == "" or vmap == null:
		return
	if journal != null and journal.visible:
		journal.close_page()
	var first := who_name.strip_edges().split(" ")[0]
	vmap.open_pin(place_id, "Last saw %s" % first if first != "" else "Last seen here")


static func prune_awaiting(awaiting: Dictionary, now: float, hearers: Array, max_s: float = 25.0) -> Dictionary:
	## The lines still waiting on an answer: those whose listener can still hear you, sent less than `max_s`
	## seconds before `now`. A new dictionary; `awaiting` is left as it was.
	var out := {}
	for id in awaiting:
		if hearers.has(int(id)) and now - float(awaiting[id]) < max_s:
			out[id] = awaiting[id]
	return out


func _starters_for(them: int, them_name: String, sub: Dictionary, asks: Array, offer: Dictionary, view: Dictionary, me_id: int) -> Array:
	return StoryThread.starters(thread_now, them, them_name, sub, asks, offer, view, me_id,
			words_only, typed_answers(), typed_hands())


func _update_thread(fresh: bool = false) -> void:
	## Lane 9: the player's one live morning thread from authoritative engine views and events.
	if not game or client == null or client.me.is_empty() or client.view.is_empty():
		thread_now = {}
		return
	var day := int(client.view.get("tick", 0)) / maxi(1, client.ticks_per_day())
	if day != _talked_day:
		if _talked_day >= 0:
			talked_to = {}  # a new morning: whom you talked with yesterday doesn't skip today's greeting
		_talked_day = day
	var who := listener()
	_shown_listener = who
	thread_now = StoryThread.active_thread(client.me, client.view, client.seen_events, names,
			client.ticks_per_day(), talked_to, {} if fresh else thread_now, who)


func _brief_build() -> void:
	## The arrival card's lines from the view now: shown or not, they follow the clock, so H brings back what is true.
	## Its hello and its Enter cue name whom Enter would talk to now (listener), as the story thread's does.
	if not brief_on or client == null or client.view.is_empty():
		return
	var family: Array = client.welcome.get("world", {}).get("family", [])
	var who := listener()
	_shown_listener = who
	brief_lines = Card.lines(client.me, family, client.view, client.seen_events, names, client.ticks_per_day(), who)
	brief_cues = Card.cues(client.view, str(names.get(who, "")), words_only, typed_answers() or typed_hands())
	brief_ver += 1


func _sync_listener_ui() -> void:
	## Keep the arrival card, Enter cue and story thread on the same listener as Enter itself.
	if not game or client == null or client.view.is_empty():
		return
	var cur := listener()
	if cur == _shown_listener:
		return
	_update_thread()
	if brief_on:
		_brief_build()


func listener() -> int:
	## Whom Enter talks to now: the one rule the Enter key, the arrival card's hello and the story thread's "Say hello
	## to" share (enter_target: whoever just spoke to you unprompted while they can hear you, else the nearest who
	## can), from the nearest worked out afresh, never last frame's. -1: nobody can hear you.
	if client == null or client.view.is_empty():
		return -1
	_near_refresh()
	return enter_target(near_to, unprompted_by, Time.get_ticks_msec() / 1000.0 - unprompted_at, hearers())


func _near_refresh() -> void:
	## near_to as it stands now: the nearest who can hear you, kept while a line is being written to them, and
	## whom the stage is open on.
	if client.view.is_empty() or not client.view.has("pos"):
		return
	var spots := _spots(hearers())
	var text := str(ui["talk_line"].text) if ui.has("talk_line") else ""
	if not (text.strip_edges() != "" and spots.has(near_to)):
		near_to = Game.nearest(spots, me_tiles(), near_to)
	if convo != null and convo.is_open() and spots.has(int(convo.target_id)):
		near_to = int(convo.target_id)  # a line goes to whom the stage is open on, unless it names someone else


func _spots(ids: Array) -> Dictionary:
	## id -> the tile each of `ids` stands on, from the view (those at your place, and those in sight).
	var out := {}
	for p in client.view.get("present", []) + client.view.get("seen", []):
		if p is Dictionary and p.get("id") != null and ids.has(int(p["id"])) and p.get("pos") != null:
			out[int(p["id"])] = Vector2(p["pos"][0], p["pos"][1])
	return out


func _aim() -> void:
	## Each frame: who stands nearest among those who can hear, and whom the line in the box would go to. While a
	## line is being written its default listener stays who it was (aipt3: a line keeps whom it was written to).
	if client.view.is_empty():
		return
	_near_refresh()
	var me := me_tiles()
	var hear := hearers()
	var spots := _spots(hear)
	var text := str(ui["talk_line"].text)
	var pass_by := hailable()
	var by := _spots(pass_by)
	near_passer = Game.nearest(by, me, near_passer)
	by.merge(spots)
	aim_now = Game.aim(text, hear, pass_by, names, int(client.me.get("id", -1)), near_to, near_passer, by, me)
	if not deal.is_empty() and not e_items.is_empty() and e_head != "" and int(client.view["tick"]) != deal_tick:
		_deal_show()  # a new tick while a deal's terms are open: what can be picked, and the times, follow the clock
	if convo_once and convo != null and near_to >= 0:
		convo_once = false
		convo.open(near_to, false)
	if deal_once and Offer.can(client.view, near_to):
		deal_once = false
		deal = {"to": near_to, "shape": "loan"} if deal_loan else {"to": near_to, "shape": "buy", "due": 0, "a": 2}  # shown, not sent
		_deal_show()
	talk_to = int(aim_now["to"])
	reach = near_to  # whom E's list is about


func _glide(delta: float) -> void:
	## Where your body is drawn while the keys don't have it: it catches up with the engine's tile within a
	## moment instead of jumping (its own day can walk it 40 tiles in a tick). Drawing only.
	var engine := Vector2(client.view["pos"][0], client.view["pos"][1]) if not client.view.is_empty() else glide
	if walking:
		glide = walk_pos
		return
	var d := glide.distance_to(engine)
	if not glide_set or d > 60.0:
		glide = engine
		glide_set = not client.view.is_empty()
		return
	glide = glide.move_toward(engine, maxf(Game.WALK_TILES_S * 1.4, d * 5.0) * delta)


func _say_game() -> void:
	## Enter in the chat line: the line goes to whoever it names among those who can hear, else to whoever stands
	## nearest. Nothing is picked from a list. With nobody to hear it the line is kept and the chat says why.
	var box: LineEdit = ui["talk_line"]
	var text := str(box.text).strip_edges()
	if text == "":
		box.release_focus()
		return
	if client.view.get("asleep", false):
		_chat_note("You are asleep. Your line is kept.", Look.BAD)
		return
	if not pending.is_empty():
		_chat_note("Not said yet: your last line is still on its way. Press Enter again in a moment.", Look.BAD)
		return
	_aim()
	var t := int(aim_now.get("to", -1))
	var who := str(names.get(t, "them"))
	match str(aim_now.get("how", "")):
		"say":
			box.text = ""
			box.release_focus()
			_send_line(t, text)
		"hail":  # walking by, too far for a line: they stop and wait, and the line is kept for when you reach them
			_choose("hail", t, "", Words.action_label("hail", who))
			_chat_note("You call out to %s. Walk up to them: your line is kept." % who)
			box.release_focus()
		_:
			_chat_note("%s Your line is kept." % str(aim_now.get("why", "")), Look.BAD)


func _send_line(t: int, text: String) -> void:
	## A line said to `t`: on its way, and on the stage at once.
	pending = {"id": client.act("say", t, "", text), "label": "Say to %s" % str(names.get(t, "them")),
			"tick": int(client.view["tick"]), "say_to": t}
	asked[t] = Words.reads_like_ask(text)
	last_said[t] = text
	talked_to[t] = true
	awaiting_reply[t] = Time.get_ticks_msec() / 1000.0
	if unprompted_by == t:
		unprompted_by = -1
	_update_thread()
	if convo != null and convo.is_open() and int(convo.target_id) != t:
		convo.open(t, false)  # a line that named someone else: the stage turns to them
	if convo != null:
		convo.note_sent(t, text, int(client.view["tick"]))  # on the stage at once, before its tick comes back


func say_to_target(t: int, text: String) -> bool:
	## Lane 9 slice C: a line to `t` that wasn't typed (a starter on the stage), said as Enter says a typed one, the
	## chat line left as it is. False, with the chat saying why, when it can't go now.
	text = text.strip_edges()
	if t < 0 or text == "" or client.view.is_empty():
		return false
	if client.view.get("asleep", false):
		_chat_note("You are asleep.", Look.BAD)
		return false
	if not pending.is_empty():
		_chat_note("Not said yet: your last line is still on its way.", Look.BAD)
		return false
	if not hearers().has(t):
		_chat_note("%s can't hear you from here." % str(names.get(t, "They")), Look.BAD)
		return false
	if game and ui["talk_line"].has_focus():
		ui["talk_line"].release_focus()
	_send_line(t, text)
	return true


func _talk_line_key(ev: InputEvent) -> void:
	## The chat line has the keys: plain text (including digits) always types into it; while empty on the stage, an
	## arrow gives your feet the keys back (the stage closes and you walk).
	if convo == null or not convo.is_open() or not (ev is InputEventKey) or not ev.pressed or str(ui["talk_line"].text) != "":
		return
	if ev.keycode in [KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT] and not ev.echo and e_items.is_empty():
		ui["talk_line"].accept_event()
		if ui["talk_line"].has_focus():
			ui["talk_line"].release_focus()
		convo.close()


func _ask_hint() -> void:
	var hint: Label = ui["talk_hint"]
	hint.text = Words.ask_hint(str(ui["talk_line"].text), int(ui["talk_chip"].selected), _typed())
	hint.visible = hint.text != ""


func _typed() -> bool:
	## text-1: whether this world gives on plain words (the welcome's talk.typed), so the chip hint would be false.
	return client != null and int(client.welcome.get("talk", {}).get("typed", 0)) == 1


func typed_answers() -> bool:
	## typed-acts (engine 100): whether plain words answer a standing ask (welcome.talk.answers == 1).
	return client != null and int(client.welcome.get("talk", {}).get("answers", 0)) == 1


func typed_hands() -> bool:
	## typed-acts (engine 100): whether plain words hand over food or coin (welcome.talk.hands == 1).
	return client != null and int(client.welcome.get("talk", {}).get("hands", 0)) == 1


static func talk_placeholder(answers: bool, hands: bool) -> String:
	## Clean-view chat rail placeholder reflecting what plain words can do in this world.
	if answers and hands:
		return "say something, answer yes/no, or give food/coin"
	if hands:
		return "say something, or give food/coin"
	if answers:
		return "say something, or answer yes/no"
	return "say something"


func _learn_names(v: Dictionary) -> void:
	Offer.learn(kinds, v)
	for p in v.get("present", []) + v.get("kin", []):
		if p is Dictionary and p.get("id") != null:
			names[int(p["id"])] = p["name"]
			if p.has("role"):
				roles[int(p["id"])] = p["role"]


func _on_inhabit_welcome(m: Dictionary) -> void:
	# a welcome starts the session over (a second one on this controller too): its backlog is fed anew, and the
	# arrival card may open once again
	_welcome_n += 1
	_caught_up = false
	brief_open = false
	brief_at = -99.0
	brief_lines = []
	brief_cues = []
	brief_shown = false
	brief_dismissed = intro_on
	_last_work_pct = -1
	_last_work_src = -1
	_fed = {}
	promises = {}
	promises_at = 0
	promises_soon = {}
	thread_now = {}
	talked_to = {}
	_talked_day = -1
	unprompted_by = -1
	unprompted_at = -99.0
	_shown_listener = -1
	near_to = -1
	halts = {}
	leaving = {}
	asked = {}
	awaiting_reply = {}
	pending = {}
	offer_out = {}
	heard_recent = []
	bubbles = []
	last_said = {}
	doing = {}
	armed = {}
	e_items = []
	e_head = ""
	e_sofar = ""
	deal = {}
	deal_tick = -1
	ledger_cue = {}
	journal_unread = false
	floaters = []
	goods_at = {}
	goods_pin = []
	goods_seen = {}
	goods_told = 0
	emotes = {}
	_emote_until = {}
	npc_pairs = {}
	orient_at = -99.0
	chat_lines.clear()
	chat_at = -99.0
	if ui.has("chat_log"):
		ui["chat_log"].text = ""
	if ui.has("feed"):
		ui["feed"].clear()
	if ui.has("said"):
		ui["said"].clear()
	if ui.has("goods_pin"):
		ui["goods_pin"].text = ""
		ui["goods_pin"].visible = false
	if ui.has("promises"):
		ui["promises"].text = ""
		ui["promises"].visible = false
	if ui.has("promises_head"):
		ui["promises_head"].visible = false
	ui["status"].text = ""
	goods_tbl = GoodsTable.from_welcome(m)
	GoodsTable.use(goods_tbl)  # the table in play, for what draws without one to hand (the stall's crates)
	source_tbl = WorkUI.from_welcome(m)
	WorkUI.current = source_tbl
	has_goods_stall = GoodsTable.has_stall(m) and not goods_tbl.is_empty()
	names[int(m["world"]["me"]["id"])] = m["world"]["me"]["name"]
	for f in m["world"]["family"] + m["world"].get("people", []):
		names[int(f["id"])] = f["name"]
		roles[int(f["id"])] = f.get("role", "")
	_learn_names(m["view"])
	walk_place = m["view"].get("place")
	_refresh_inhabit()
	_update_thread(true)
	if convo != null:
		convo.reset()
	# the backlog follows the welcome in chunks (_on_events catches up on the first); with none, this does
	get_tree().create_timer(1.0).timeout.connect(_catch_up_for.bind(_welcome_n))
	if game and ui.has("talk_line"):
		ui["talk_line"].placeholder_text = talk_placeholder(typed_answers(), typed_hands())
	if brief_on:
		_brief_build()  # it opens with the backlog in (_brief_first): the promises and asks are in what follows
	elif orient_at < 0.0:
		orient_at = Time.get_ticks_msec() / 1000.0
	if arc != null:
		arc.reset(int(m["view"].get("tick", 0)))
		arc.take_view(m["view"], int(m["world"]["me"]["id"]))
		if journal != null:
			journal.heard_log.clear()
			journal._taken.clear()
			journal._heard_keys.clear()
			journal.people.clear()
			journal._key = ""
			journal._last_prices = {}
			journal.take_view(m["view"], int(m["world"]["me"]["id"]), names)
		if stall != null:
			stall._last_prices = {}
			stall._key = ""
		if vmap != null:
			vmap.pinned_place = ""
			vmap.pinned_label = ""
		if pockets != null:
			pockets._key = ""
		_take_prices(m["view"])
		arc.arrive(str(m["world"]["me"]["name"]))
	if deck != null:
		deck.reset()
	_stall_walk = -99
	_source_walk = {}
	tasks_by_day = {}
	purse = {}
	chest_read = {}
	signs_seen = []
	_sign_ids = {}
	_dawn_prices = {}
	_intro_held = false
	_market_nudged = false
	if board != null:
		board.close()
		board.forget()  # another body or session: no reading of the board is this one's yet (the dawn card's "read yesterday")
	if dawn != null:  # a new session: no card for the day it arrives on (the vignette's), none said yet
		dawn.reset()
		dawn.arrive(Almanac.day_index(int(m["view"].get("tick", 0)), client.ticks_per_day()))
	if game:
		_progress_view(m["view"])
	if intro != null:
		intro._ever = false
		intro._state = "closed"
		intro.visible = false
		intro.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var wmap = get_parent().get("map") if get_parent() != null else null
	if wmap != null and wmap.has_method("reset_fx"):
		wmap.reset_fx()
	_sync_deck_and_intro([])


func _catch_up_for(n: int) -> void:
	if n == _welcome_n:
		_catch_up()


func _catch_up() -> void:
	## Today's earlier events from the welcome's backlog, once, so a paused or slow world isn't a blank feed.
	if _caught_up or client.view.is_empty():
		return
	_caught_up = true
	_feed(_unfed(_today(client.seen_events)))
	if game:
		_refresh_promises(false)
	_update_thread(true)
	_brief_first()
	_sync_deck_and_intro([])


func _on_events(_evs: Array) -> void:
	## A chunk of the welcome's backlog (an "events" frame), however late it comes (a paused world sends no tick to
	## carry it): the first catches up on today's; each later one feeds what of today's it brings that was not fed,
	## and the story thread and the arrival card follow it then, open or not, not on the next tick.
	if client.view.is_empty():
		return
	if not _caught_up:
		_catch_up()
		return
	_feed(_unfed(_today(client.seen_events)))
	if game:
		_refresh_promises(false)
	_update_thread(true)
	_brief_first()
	_sync_deck_and_intro([])


func _today(evs: Array) -> Array:
	var tick := int(client.view.get("tick", 0))
	var day0 := tick - tick % maxi(1, client.ticks_per_day())
	return evs.filter(func(e): return int(e.get("tick", 0)) >= day0)


func _unfed(evs: Array) -> Array:
	## Those of `evs` _feed has not taken in this session, now marked as taken.
	var out := []
	for e in evs:
		var id = e.get("id")
		if id != null:
			if _fed.has(int(id)):
				continue
			_fed[int(id)] = true
		out.append(e)
	return out


func _brief_first() -> void:
	## The arrival card, built from the view and every event the welcome's backlog has carried so far (a promise
	## made before the player arrived names this body, so it is there), and opened once a session unless the
	## player put it away with H; open already, it is rebuilt in place as each chunk lands.
	if not brief_on:
		return
	_brief_build()
	if not brief_shown and not brief_dismissed:
		_brief_set(true)


func _feed(evs: Array) -> void:
	for e in evs:
		var whose := int(e.get("actor", -1))
		if e["kind"] == "halt" and whose != int(client.me["id"]):
			halts[whose] = int(e["data"].get("depart", e["tick"]))  # they stand and wait for you until then
		elif e["kind"] in ["activity", "arrive"]:
			halts.erase(whose)  # they walked on
		elif e["kind"] == "receipt" and whose == int(client.me["id"]):
			got_past = bool(e["data"].get("ok", false))
		if e["kind"] == "reply" and e["data"].has("why") and not asked.get(int(e["actor"]), true):
			e = e.duplicate(true)  # why they can't give is said under an ask for food, not under small talk
			e["data"].erase("why")
		if whose == int(client.me["id"]) and e["kind"] in ["moved", "wake"]:
			walk_no = ""
		elif whose == int(client.me["id"]) and e["kind"] == "receipt" and str(e["data"].get("action", "")) == "walk" \
				and not e["data"].get("ok", false):
			if walk_no == str(e["data"].get("why", "")):
				continue  # hold-2: said once (the playtest got bedtime's refusal three times for one held key)
			walk_no = str(e["data"].get("why", ""))
		var line := Words.describe(e, client.me, names, kinds)
		var moved := Words.goods_line(e, client.me, names, kinds)
		var own := own_e157_words(e, int(client.me["id"]), names)
		if not own.is_empty():  # Engine 157 (C-EI): your own work for someone, sale of food or gift, in its page's words
			line = str(own["line"])
			moved = line if bool(own.get("pin", false)) else ""
		if moved != "":
			_pin_goods(int(e["tick"]), moved, Words.goods_sign(e, client.me) if own.is_empty() else int(own.get("sign", 1)))
		line += _offer_answer(e, evs)
		if line != "":
			var at := "[color=#8a93a6]%s[/color]  %s\n" % [Words.clock(int(e["tick"]), client.ticks_per_day()).split(", ")[1], line]
			_append(ui["feed"], at)
			# clean view: the chat takes the lines worth reading as they happen (a change to what you carry has
			# its green line from _pin_goods); the day's backlog stays out of it
			if game and moved == "" and _fresh(int(e["tick"])) and (Game.in_chat(e, int(client.me["id"])) or bool(own.get("chat", false))):
				if Game.yours(e, int(client.me["id"])):
					_chat_add(line)
				elif _within(whose, Game.HEAR_TILES):  # other people's talk, from close by, in a quieter colour
					_chat_add("[color=#%s]%s[/color]" % [Look.MUTED.to_html(false), line])
			if e["kind"] == "reply" and str(e["data"].get("next", "")) == "leave" and e["data"].get("with") != null \
					and int(e["data"]["with"]) == int(client.me["id"]):
				leaving[int(e["actor"])] = int(e["tick"])  # pt11: not a Talk target while they walk off
			if e["kind"] in ["said", "reply", "deal", "ask", "offered", "voiced"]:  # say-1: spoken words (talk-1: and deals, asks; deal-1: offers; relay-2b: what villagers say to each other) go where talk is read
				_append(ui["said"], at)
				var words := str(e["data"].get("text" if e["kind"] == "said" else "says", ""))
				var d_ev: Dictionary = e.get("data", {})
				var to_val = d_ev.get("to") if e["kind"] == "voiced" else d_ev.get("with")
				var to_id := int(to_val) if typeof(to_val) in [TYPE_INT, TYPE_FLOAT] else -1
				var me_id_ev := int(client.me["id"])
				if _caught_up:
					if words != "":
						if whose >= 0 and to_id >= 0 and whose != me_id_ev and to_id != me_id_ev:
							npc_pairs[whose] = {"with": to_id, "at": Time.get_ticks_msec() / 1000.0}
						_bubble(int(e["actor"]), words, to_id == me_id_ev, 0.0)
					elif e["kind"] in ["reply", "voiced"] and not d_ev.has("says") and to_id == me_id_ev and _fresh(int(e["tick"])):
						var mv = load("res://scripts/map_view.gd")
						ledger_cue = {"text": mv.apart_line(str(names.get(whose, "Someone"))), "tone": "muted",
								"born": Time.get_ticks_msec() / 1000.0}
	if journal != null:
		_slice_c_feed(evs)


func _slice_c_feed(evs: Array) -> void:
	## Lane 4 slice C: the journal and the session's recap take each event in; a fresh one of yours has its sound,
	## and a promise made rises off your body ("Promised") with a mark over the other's head.
	var me_id := int(client.me["id"])
	journal.take_events(evs, me_id, names, roles, goods_tbl)
	if arc.start_tick >= 0:
		arc.take_events(evs, me_id, arc.start_tick, names)
	if not _caught_up:
		return
	var wmap = get_parent().get("map") if get_parent() != null else null
	var fresh_evs := []
	for e in evs:
		if not _fresh(int(e["tick"])):
			continue
		fresh_evs.append(e)
		var d: Dictionary = e.get("data", {})
		var mine: bool = e.get("actor") != null and int(e["actor"]) == me_id
		match str(e["kind"]):
			"said":
				if mine:
					_want_sound("say")
			"reply":
				if typeof(d.get("with")) in [TYPE_INT, TYPE_FLOAT] and int(d["with"]) == me_id:
					_want_sound("reply")
			"contract":
				var parties: Array = d.get("parties", [])
				if parties.any(func(x): return int(x) == me_id):
					_want_sound("promise")
					floaters.append({"text": "Promised", "kind": "promise", "born": Time.get_ticks_msec() / 1000.0})
					for x in parties:
						if int(x) != me_id:
							_emote(int(x), "promise", 3.0)
			"kept", "mended":
				if mine or (typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] and int(d["to"]) == me_id):
					_want_sound("kept")
					var ktext := ("Kept your word" if mine else "They kept their word") if str(e["kind"]) == "kept" else "Word made good"
					floaters.append({"text": ktext, "kind": "promise", "born": Time.get_ticks_msec() / 1000.0})
					if wmap != null and wmap.has_method("spawn_celebrate"):
						wmap.spawn_celebrate(me_id)
					var to_k := int(d["to"]) if typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] else -1
					if wmap != null and wmap.has_method("spawn_transfer") and e.get("actor") != null and to_k >= 0 \
							and Words.goods_line(e, client.me, names, kinds) != "":
						wmap.spawn_transfer(int(e["actor"]), to_k, "goods", "")
			"breach":
				if mine or (typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] and int(d["to"]) == me_id):
					_want_sound("broken")
					floaters.append({"text": "Promise broken", "kind": "broken", "born": Time.get_ticks_msec() / 1000.0})
					if not mine and e.get("actor") != null:
						_emote(int(e["actor"]), "broken", 3.0)
			"made", "spent", "sell_good", "receipt":  # economy-1: your goods, made, used, bought or sold, rise off your body
				var fl := GoodsTable.floater(e, me_id, goods_tbl)
				if not fl.is_empty():
					fl["born"] = Time.get_ticks_msec() / 1000.0
					floaters.append(fl)
				var snd := GoodsTable.sound_for(e, me_id)
				_want_sound(snd)
				if str(e["kind"]) == "receipt" and mine and stall != null and StallUI.is_page_receipt(str(d.get("action", ""))):
					stall.take_receipt(e)  # P0-3: the stall page's foot says how it went, from the engine's receipt (and a food sale's)
				if str(e["kind"]) == "receipt" and mine and board != null and str(d.get("action", "")) == "give_chest":
					board.take_receipt(e)  # Engine 157: the board's foot, while it is open (the chat has the line either way)
				if str(e["kind"]) == "made" and mine:
					if wmap != null and wmap.has_method("spawn_work_burst"):
						wmap.spawn_work_burst(-1, str(d.get("good", d.get("what", ""))))
					if snd == "":
						_want_sound("work_hit")
				elif str(e["kind"]) == "receipt" and bool(d.get("ok", false)) \
						and str(d.get("action", "")) in ["give", "give_food", "give_coin", "hand", "buy_food", "buy_from", "buy_good"]:
					var actor_r := int(e["actor"]) if e.get("actor") != null else -1
					var to_r := int(d["to"]) if typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT] else -1
					if (actor_r == me_id or to_r == me_id) and actor_r >= 0 and to_r >= 0:
						if wmap != null and wmap.has_method("spawn_transfer"):
							var tkind := "coin" if str(d.get("action", "")) == "give_coin" or d.has("coin") \
									else ("food" if str(d.get("action", "")) in ["give", "give_food", "buy_food"] else "goods")
							wmap.spawn_transfer(actor_r, to_r, tkind, "")
						if snd == "" and LedgerCue.sound_for([e], me_id) == "":
							_want_sound("sparkle")
			"deal":
				if bool(d.get("ok", false)) and e.get("actor") != null and typeof(d.get("to")) in [TYPE_INT, TYPE_FLOAT]:
					var actor_d := int(e["actor"])
					var to_d := int(d["to"])
					if actor_d == me_id or to_d == me_id:
						var gives = d.get("gives", {})
						var gets = d.get("gets", {})
						if wmap != null and wmap.has_method("spawn_transfer"):
							if gives is Dictionary and not gives.is_empty():
								wmap.spawn_transfer(actor_d, to_d,
										"coin" if gives.has("coin") else ("food" if gives.has("food") else "goods"), "")
							if gets is Dictionary and not gets.is_empty():
								wmap.spawn_transfer(to_d, actor_d,
										"coin" if gets.has("coin") else ("food" if gets.has("food") else "goods"), "")
						_want_sound("sparkle")
	if not fresh_evs.is_empty():
		var cues := LedgerCue.from_events(fresh_evs, me_id, names, kinds, client.ticks_per_day())
		if not cues.is_empty():
			var last: Dictionary = cues[-1]
			ledger_cue = {"text": str(last["text"]), "tone": str(last["tone"]), "born": Time.get_ticks_msec() / 1000.0}
		if journal != null and not journal.visible:
			for e in fresh_evs:
				if str(e.get("kind", "")) in ["contract", "kept", "breach", "mended", "missed"] and ConvoStage.involves(e, me_id):
					journal_unread = true
					break
		_want_sound(LedgerCue.sound_for(fresh_evs, me_id))


func _take_prices(v: Dictionary) -> void:
	## Slice B: a view's prices. The journal logs a shift; the stall's page follows the view (and closes away from
	## the market); a shift rises off your body while you stand at the market or have the page open.
	journal.take_prices(v, goods_tbl)
	var open: bool = stall.is_open()
	var shifts: Array = stall.take_view(v)
	if open or str(v.get("place", "")) == "market":
		for x in shifts:
			var many: String = goods_tbl.label(str(x["id"]), 2)
			floaters.append({"text": "%s: %d coin" % [many.left(1).to_upper() + many.substr(1), int(x["now"])], "kind": "price",
					"born": Time.get_ticks_msec() / 1000.0})
	if v.has("stall") and (stall_once or int(v.get("tick", 0)) - _stall_walk <= 3):
		stall_once = false
		_stall_walk = -99
		stall.open()


func _choose_good(action: String, good: String, label: String) -> void:
	## Slice B: a buy or a sale at the goods stall, a good by its id (live_client.act's `good`), sent now: one at a
	## time, as every act is.
	if not pending.is_empty():
		_chat_note("Your last act hasn't landed yet. Try again in a moment.")
		return
	armed = {}
	pending = {"id": client.act(action, -1, "", "", "", -1, -1, null, null, null, good), "label": label,
			"tick": int(client.view["tick"])}
	if sfx != null:
		sfx.play("click")
	_refresh_inhabit()


func _choose_work_at(source_id: int, label: String, for_id := -1) -> void:
	## Make-work-real: start timed work at source `source_id` (`{"action": "work_at", "source": id}`). Engine 157 (C-EI):
	## with `for_id`, the field's work is for that villager (`{"action": "work_at", "source": id, "for": id}`, by
	## live_client.act_args), only where the server takes `for`: never sent without it, as plain work under its label.
	if for_id >= 0 and not client.supports_act_field("for"):
		_chat_note("That can't be done in this world.", Look.BAD)
		return
	if not pending.is_empty():
		_chat_note("Your last act hasn't landed yet. Try again in a moment.")
		return
	armed = {}
	var id: String = client.act_args("work_at", {"source": source_id, "for": for_id}) if for_id >= 0 \
			else client.act("work_at", -1, "", "", "", -1, -1, null, null, null, "", source_id)
	pending = {"id": id, "label": label, "tick": int(client.view["tick"])}
	if sfx != null:
		sfx.play("click")
	_refresh_inhabit()


func _sell_food(count: int) -> void:
	## Engine 157 (P1-4, C-EI): the stall page's food row (a chip, 0 or Shift+0): sell `count` of the food you can spare
	## (`{"action": "sell_food", "count": n}`), one act at a time as a good's buy or sale (_choose_good). Only where the
	## server takes `count`; its receipt's words go in the page's foot.
	if count <= 0 or not client.supports_act_field("count"):
		return
	if not pending.is_empty():
		_chat_note("Your last act hasn't landed yet. Try again in a moment.")
		return
	armed = {}
	pending = {"id": client.act_args("sell_food", {"count": count}), "label": "Sell %d food at the market" % count,
			"tick": int(client.view["tick"])}
	if sfx != null:
		sfx.play("click")
	_refresh_inhabit()


func _give_chest(what: String, count: int) -> void:
	## Engine 157 (C-E3, C-EI): a give chip on the notice board, or its key: give the village `count` of `what`, coin into
	## its chest or food into its granary (`{"action": "give_chest", "what": what, "count": n}`), one act at a time. Only
	## where the server takes `what` and `count`; the receipt's words go in the board's foot and the chat.
	if count <= 0 or not what in ["coin", "food"] or not (client.supports_act_field("what") and client.supports_act_field("count")):
		return
	if not pending.is_empty():
		_chat_note("Your last act hasn't landed yet. Try again in a moment.")
		return
	armed = {}
	var label := ("Give %d coin to the village chest" % count) if what == "coin" else "Give %d food to the granary" % count
	pending = {"id": client.act_args("give_chest", {"what": what, "count": count}), "label": label,
			"tick": int(client.view["tick"])}
	if sfx != null:
		sfx.play("click")
	_refresh_inhabit()


func _emote(id: int, name: String, secs: float) -> void:
	emotes[id] = name
	_emote_until[id] = Time.get_ticks_msec() / 1000.0 + secs


func _emotes_age() -> void:
	var now := Time.get_ticks_msec() / 1000.0
	for id in _emote_until.keys():
		if now > float(_emote_until[id]):
			_emote_until.erase(id)
			emotes.erase(id)


func _pin_goods(tick: int, line: String, sign := 1) -> void:
	## hold-2: one line for a change to what you carry, kept in its fixed spot (the last two). §1.5 #1: green for
	## what came to you (or a trade), plain words for what only went (`sign` < 0: the tithe, a meal, a gift).
	goods_told += 1
	goods_pin.append("[color=#8a93a6]%s[/color]  [color=#%s]%s[/color]" % [
			Words.clock(tick, client.ticks_per_day()).split(", ")[1], pin_colour(sign, false), line])
	goods_pin = goods_pin.slice(-2)
	ui["goods"].text = "\n".join(goods_pin)
	if game and _fresh(tick):
		_chat_add("[color=#%s]%s[/color]" % [pin_colour(sign, true), line])


static func pin_colour(sign: int, clean: bool) -> String:
	## A goods line's colour, as html: an outflow in the plate's plain words (Look.TEXT), else green (the clean
	## view's Look.GOOD; the classic feed's own green).
	if sign < 0:
		return Look.TEXT.to_html(false)
	return Look.GOOD.to_html(false) if clean else "80d080"


func _within(id: int, tiles: float) -> bool:
	## Whether villager `id` stands within `tiles` of your body, by the view's tiles.
	var at := _spots([id])
	return at.has(id) and me_tiles().distance_to(at[id]) <= tiles


func _fresh(tick: int) -> bool:
	## Whether an event of this tick is news: of the view's tick or the one before, not from the day's backlog.
	return client.view.is_empty() or tick >= int(client.view["tick"]) - 1


func _check_goods(v: Dictionary) -> void:
	## hold-2: the view is the engine's own count of what you carry. If it changed and no event's line said so
	## since the last view, the change is said plainly, so no change goes without its line.
	var now := {"food": int(v.get("food", 0)), "coin": int(v.get("coin", 0)), "things": v.get("carried", []).size()}
	if v.get("goods") is Dictionary:  # economy-1: and each good
		now["goods"] = (v["goods"] as Dictionary).duplicate()
	var diff := Words.goods_diff(goods_seen, now, goods_tbl)
	if not goods_seen.is_empty() and diff != "" and goods_told == 0:
		_pin_goods(int(v["tick"]), "What you carry changed: %s." % diff, Words.carry_sign(goods_seen, now))
	if game and not goods_seen.is_empty():  # clean view: a count that changed rises off your body and marks its number
		for k in ["food", "coin"]:
			var d: int = int(now[k]) - int(goods_seen[k])
			if d != 0:
				var t := Time.get_ticks_msec() / 1000.0
				var text := "%+d %s" % [d, k]
				if not floaters.any(func(f): return str(f.get("text", "")) == text and t - float(f["born"]) < 1.0):
					floaters.append({"text": text, "good": d > 0, "born": t})  # once: a sale at the stall floats its own
				goods_at[k] = [t, signi(d)]
				_want_sound(k)
	goods_seen = now
	goods_told = 0


static func own_e157_words(e: Dictionary, me_id: int, names: Dictionary) -> Dictionary:
	## Engine 157 (Wave E C-EI): the words for your own events that only Engine 157 sends, from the pages that word them
	## (the verb tables name none of these acts before Engine 157's land): {line, pin, sign, chat}, or {} for any other
	## event, whose describe() words stand. `line` stands for describe()'s; `pin`: it is also the line for what you carry
	## (goods_line's, signed `sign`); `chat`: the clean view's chat shows it though it went through.
	## - a field worked for someone: its `produce` {food, source, for} (work_ui.produce_for_feed_line: the food stays in
	##   your pack, so never "gave"), and its work_at receipt's start ("Started on the field for Rodelu.");
	## - a sale of food: its receipt (stall_ui.food_receipt_words; a sale that went has the `sell` line too, as ever);
	## - a gift to the village: its give_chest receipt (notice_board.receipt_line), coin or food that went out.
	if e.get("actor") == null or int(e["actor"]) != me_id:
		return {}
	var d: Dictionary = e.get("data") if e.get("data") is Dictionary else {}
	match str(e.get("kind", "")):
		"produce":
			var worked := WorkUI.produce_for_feed_line(e, names)
			if worked != "":
				return {"line": worked, "pin": true, "sign": 1}
		"receipt":
			match str(d.get("action", "")):
				"work_at":
					var started := WorkUI.work_for_start_line(e, names)
					if started != "":
						return {"line": started, "chat": true}
				"sell_food":
					var sold := StallUI.food_receipt_words(e)
					if sold != "":
						return {"line": sold if bool(d.get("ok", false)) else "[color=#e07070]%s[/color]" % sold}
				"give_chest":
					var gave := NoticeBoard.receipt_line(e)
					if gave != "":
						var ok := bool(d.get("ok", false))
						return {"line": gave if ok else "[color=#e07070]%s[/color]" % gave, "pin": ok, "sign": -1}
	return {}


func _offer_answer(e: Dictionary, evs: Array) -> String:
	## deal-1: under a villager's answer to your offer, whether it was a no. A yes is followed by its deal, which
	## has a line of its own (also when the yes could no longer be had); a refused offer stops waiting too.
	var d: Dictionary = e.get("data", {})
	if e["kind"] == "receipt" and str(d.get("action", "")) in Words.OFFER_ACTS and d.get("to") != null \
			and not (d.get("ok", false) and str(d.get("why", "")) == "offered"):
		offer_out.erase(int(d["to"]))
	if e["kind"] == "deal" and str(d.get("why", "")) == "gone" and d.get("to") != null:
		offer_out.erase(int(d["to"]))  # you walked off before they answered: no reply is coming
	if e["kind"] != "reply" or not d.has("answer") or not offer_out.has(int(e["actor"])) \
			or d.get("with") == null or int(d["with"]) != int(client.me["id"]):
		return ""
	offer_out.erase(int(e["actor"]))
	for x in evs:
		if x["kind"] == "deal" and str(x["data"].get("move", "")) == "offer" and int(x["data"].get("to", -1)) == int(e["actor"]) \
				and int(x["id"]) > int(e["id"]):
			return ""
	return "\n    [color=#8a93a6]No trade: nothing changed hands.[/color]"


func _append(panel: RichTextLabel, text: String) -> void:
	## aipt1 fix 5: the log panels didn't follow new lines; show the newest after each one.
	panel.append_text(text)
	panel.scroll_to_line(maxi(0, panel.get_line_count() - 1))


func _on_heard(m: Dictionary) -> void:
	if journal != null:
		journal.take_heard(m)
		convo.take_heard(m)
	var said_lines := []
	for x in m.get("lines", []):
		said_lines.append([x.get("who"), x.get("text")])
	var key := JSON.stringify(said_lines)
	if heard_recent.has(key):
		return  # aipt1 fix 5: 46 of 181 overheard lines repeated word for word; a repeat isn't shown again
	heard_recent.append(key)
	if heard_recent.size() > 40:
		heard_recent.pop_front()
	var line := Words.heard(m, client.ticks_per_day())
	if line != "":
		_append(ui["said"], line + "\n")
		if game and (m.get("to_player", false) or Game.overheard(m.get("lines", []),
				_spots(m.get("lines", []).map(func(x): return int(x.get("who", -1)))), me_tiles(), int(client.me["id"]))):
			var words := line.substr(line.find("[/color]  ") + 10) if line.begins_with("[color=#8a93a6]") else line  # without its time
			_chat_add(words.replace("\n         ", "\n") if m.get("to_player", false) else "[color=#%s]%s[/color]" % [Look.MUTED.to_html(false), words.replace("\n         ", "\n")])
	var lines: Array = m.get("lines", [])
	var me_id := int(client.me["id"])
	for i in lines.size():  # one after another, as a conversation is spoken; thinking aloud gets no bubble
		if str(lines[i].get("to", "")) == "self":
			continue
		var to_me: bool = lines[i].get("to") != null and str(lines[i].get("to")) == str(client.me["id"])
		_bubble(int(lines[i]["who"]), str(lines[i]["text"]), to_me or (bool(m.get("to_player", false)) and not lines[i].has("to")), i * 2.0)
		var who := int(lines[i]["who"]) if lines[i].get("who") != null else -1
		var to_id := int(lines[i]["to"]) if typeof(lines[i].get("to")) in [TYPE_INT, TYPE_FLOAT] else -1
		if who >= 0 and to_id >= 0 and who != me_id and to_id != me_id:
			npc_pairs[who] = {"with": to_id, "at": Time.get_ticks_msec() / 1000.0}
		if to_me and who >= 0 and who != me_id:
			_spoken_to(who)


func _spoken_to(who: int) -> void:
	## Lane 9 slice C: `who` said a line to you. An answer to you (you spoke to them, or the stage is on them) is
	## talk between you; otherwise they spoke first, and Enter turns to them for a while.
	var on_them: bool = convo != null and convo.is_open() and int(convo.target_id) == who
	var awaited := int(pending.get("say_to", -1)) == who or awaiting_reply.has(who)
	awaiting_reply.erase(who)  # they answered
	if talked_to.has(who) or on_them or awaited:
		talked_to[who] = true
		_update_thread()
	if not on_them and not awaited:
		unprompted_by = who
		unprompted_at = Time.get_ticks_msec() / 1000.0
		_sync_listener_ui()


func _bubble(who: int, text: String, to_me: bool, delay: float) -> void:
	## V3: words over their speaker, for BUBBLE_S seconds (drawing only; the log keeps every line).
	## Living-world pacing: rapid overheard NPC lines queue briefly instead of wiping an unread bubble mid-read.
	var now := Time.get_ticks_msec() / 1000.0
	var mine := who == int(client.me["id"])
	var mv = load("res://scripts/map_view.gd")
	var paced: float = mv.bubble_delay(bubbles, who, to_me, mine, now, delay)
	if mine or to_me or paced <= delay:
		bubbles = bubbles.filter(func(b): return b["who"] != who or b["born"] > now)
	bubbles.append({"who": who, "text": text, "mine": mine, "to_me": to_me,
			"born": now + paced, "life": Game.bubble_s(text) if game else 6.0})


func _on_inhabit_tick(m: Dictionary) -> void:
	var v: Dictionary = m["view"]
	_learn_names(v)
	var here := {}
	for p in v["present"]:
		if p is Dictionary and p.get("id") != null:
			here[int(p["id"])] = true
	for id in doing.keys():
		if not here.has(id):
			doing.erase(id)
	var evs: Array = m["events"]
	last_tick_evs = evs
	var first_tick := not _caught_up
	if first_tick:  # the first tick before the catch-up timer: today's backlog, this tick's included
		_caught_up = true
		evs = _today(client.seen_events)
	evs = _unfed(evs)
	if journal != null:
		journal.take_view(v, int(client.me["id"]), names)
		arc.take_view(v, int(client.me["id"]))
		_take_prices(v)
	_feed(evs)
	_check_goods(v)
	_walk_lines(evs)
	for e in evs:
		if e.get("actor") != null and here.has(int(e["actor"])):
			match e["kind"]:
				"activity":
					doing[int(e["actor"])] = "came to " + str(Words.VERB.get(str(e["data"].get("activity")), e["data"].get("activity")))
				"talk":
					doing[int(e["actor"])] = "talking with " + Words._who(e["data"].get("with"), int(client.me["id"]), names)
				"eat":
					doing[int(e["actor"])] = "eating"
				"sleep":
					doing[int(e["actor"])] = "asleep"
	_take_receipts(evs)
	_plan_skip_failed()
	_lost_lines(evs)
	_answers(evs)
	if say_once != "" and not v["asleep"]:
		for p in v["present"]:
			if p is Dictionary and p.get("id") != null and not p.get("asleep", false):
				client.act("say", int(p["id"]), "", say_once)
				say_once = ""
				break
	if not pending.is_empty() and not pending.get("step", false) and int(v["tick"]) > int(pending["tick"]):
		pending = {}  # its receipt is in this tick's lines
	_take_source_walk(v)
	_plan_run()
	_refresh_inhabit()
	if game:
		_progress_view(v)  # with the promises' book followed to this tick, for the dawn card's "Due today"
	_update_thread(first_tick)
	_brief_first()  # the first tick may beat the catch-up timer: it has the backlog too
	_check_work_fx(v)
	_sync_deck_and_intro(evs)


func _on_early(m: Dictionary) -> void:
	## E4: the player's act applied mid-tick; its receipt is here now, not with the tick.
	if m.has("view"):  # protocol 3: a walk's answer, with who is here now
		_learn_names(m["view"])
		if stall != null:
			_take_prices(m["view"])
		if game:
			_progress_view(m["view"])
	if not _caught_up:
		return  # the catch-up on the first tick reads seen_events, these included
	_feed(_unfed(m["events"]))
	_walk_lines(m["events"])
	_take_receipts(m["events"])
	if m.has("view"):
		_take_source_walk(m["view"])
	_lost_lines(m["events"])
	_answers(m["events"])
	_plan_run()
	_refresh_inhabit()
	_update_thread()
	if brief_on:
		_brief_build()
	if m.has("view"):
		_check_work_fx(m["view"])
	_sync_deck_and_intro(m["events"])


func on_ack(m: Dictionary) -> void:
	if m["status"] == "applied" and pending.get("id") == m["id"]:
		pending["event"] = int(m["event"])
		if pending.get("step", false):
			plan_act = int(m["event"])
			_take_receipts(client.seen_events.filter(func(e): return int(e["tick"]) >= int(pending["tick"])))
		elif _answered(int(m["event"])):
			pending = {}  # time-1b: it landed as it arrived, its receipt ahead of this ack; the next act can go now
			_refresh_inhabit()
	elif m["status"] == "rejected" and pending.get("id") == m["id"]:
		_append(ui["feed"], "[color=#e07070]Not sent: %s (%s).[/color]\n" % [pending["label"], m.get("reason", "")])
		if game:
			_chat_add("[color=#%s]Not sent: %s (%s).[/color]" % [Look.BAD.to_html(false), pending["label"], m.get("reason", "")])
		if pending.get("step", false):
			plan_state = "failed: " + str(m.get("reason", "rejected"))
		if pending.has("say_to"):  # aipt3: a refused line isn't dropped either
			_return_line(int(pending["say_to"]))
		pending = {}
		_refresh_inhabit()


func _answered(act: int) -> bool:
	## Whether the receipt for this act of ours is already here (time-1b: every act but a line lands at once).
	var evs: Array = client.seen_events
	for i in range(evs.size() - 1, max(evs.size() - 33, -1), -1):
		var e: Dictionary = evs[i]
		if e["kind"] == "receipt" and not e["parents"].is_empty() and int(e["parents"][0]) == act:
			return true
		if int(e["id"]) < act:
			break
	return false


func _take_receipts(evs: Array) -> void:
	## Receipts for the plan's step in hand; settle it, and send the next step when it's done.
	if plan_act < 0 or plan_q.is_empty():
		return
	for e in evs:
		if e["kind"] in ["receipt", "meet"] and not e["parents"].is_empty() and int(e["parents"][0]) == plan_act \
				and not plan_receipts.any(func(r): return r["id"] == e["id"]):
			plan_receipts.append(e)
	var st := Plan.settle(plan_q[0], plan_receipts, int(client.view.get("tick", 0)) - plan_sent)
	if st.begins_with("failed") and not plan_state.begins_with("failed"):
		plan_failed = int(client.view.get("tick", 0))
	plan_state = st
	if st != "wait" and pending.get("step", false):
		pending = {}
	if st == "done":
		var bought := Plan.bought(plan_q[0], plan_receipts)
		_plan_pop()
		if bought and not plan_q.is_empty() and plan_q[0]["action"] == "buy_food":
			_plan_pop()  # aipt1 fix 2: the market trip bought on arrival; a queued buy would only fail "not offered"


func _plan_skip_failed() -> void:
	## aipt1 fix 3: a failed step showed its reason for a tick, then stayed at the head and blocked the plan until
	## Clear. It now says why in the log and the plan goes on with the next step.
	if not plan_state.begins_with("failed") or plan_q.is_empty() or int(client.view.get("tick", 0)) <= plan_failed:
		return
	var why := plan_state.trim_prefix("failed: ")
	_append(ui["feed"], "[color=#e07070]Skipped in your plan: %s (%s).[/color]\n" % [plan_q[0]["label"], Words.WHY.get(why, why)])
	_plan_pop()


func _plan_pop() -> void:
	plan_q.pop_front()
	plan_state = ""
	plan_act = -1
	plan_receipts = []


func _plan_button(k: String) -> void:
	match k:
		"Next":
			if plan_state == "hold":
				_plan_pop()
		"Retry":
			if plan_state.begins_with("failed"):
				plan_state = ""
				plan_act = -1
				plan_receipts = []
		"Clear":
			plan_q = []
			plan_state = ""
			plan_act = -1
			plan_receipts = []
	_plan_run()
	_refresh_inhabit()


func _plan_run() -> void:
	## Sends the head step when nothing else is in flight and it hasn't been sent.
	if plan_q.is_empty() or plan_state != "" or not pending.is_empty() or client.view.is_empty() or client.view["asleep"]:
		return
	var s: Dictionary = plan_q[0]
	pending = {"id": client.act(s["action"], int(s["target"]), str(s["place"])), "label": s["label"],
			"tick": int(client.view["tick"]), "step": true}
	plan_state = "wait"
	plan_sent = int(client.view["tick"])


func hailable() -> Array:
	## reach-1: whom the server offers to call out to: those walking by in sight this tick.
	return client.view.get("offer", {}).get("hail", []).map(func(x): return int(x))


func hearers() -> Array:
	## Who can hear you now: the people here and awake (the server checks again when it applies).
	var v: Dictionary = client.view
	var ids := []
	if not v.get("asleep", true):
		for p in v.get("present", []) + Words.in_reach(v):  # reach-1: or within a tile of you, in the open
			# Someone who answered you and walked away is still listed for the tick they leave on: a line to them
			# would arrive after they'd gone (pt11, Steering 2026-11-18 23:52Z).
			if p is Dictionary and p.get("id") != null and not p.get("asleep", false) and int(v["tick"]) - int(leaving.get(int(p["id"]), -99)) > 2:
				ids.append(int(p["id"]))
	return ids


func _refresh_talk() -> void:
	## Whom the line goes to is the Talk box's own rule (talk_box.gd): a pick stays the pick, and a line being
	## written keeps its listener.
	if game:  # the clean view has no list: whom a line goes to is worked out each frame (_aim)
		return
	var v: Dictionary = client.view
	talk_order = Keys.stable(talk_order, hearers())  # hold-2: the list keeps its order as people come and go
	var ids := talk_order
	var box: LineEdit = ui["talk_line"]
	var has_text := str(box.text).strip_edges() != ""
	var was := talk_to
	talk_to = talk.settle(ids, has_text)
	var who: OptionButton = ui["talk_who"]
	var key := JSON.stringify([ids, talk_to])
	if key != _talk_key and not who.get_popup().visible:
		_talk_key = key
		who.clear()
		for i in ids:
			who.add_item(TalkBox.who(i, names, roles), i)
		who.select(who.get_item_index(talk_to) if talk_to >= 0 else -1)
	if not who.get_popup().visible:  # the list names each one's role; the button, the name alone (the note has both)
		who.text = str(names.get(talk_to, "")) if talk_to >= 0 else ("Pick who" if not ids.is_empty() else "")
	ui["talk_note"].text = talk.note(ids, has_text, names, roles)
	ui["talk_note"].tooltip_text = ui["talk_note"].text
	if was >= 0 and talk_to < 0 and has_text and not box.has_focus():
		box.select_all_on_focus = true  # a line left waiting for someone who has gone: the next click selects it whole
	# aipt2 x5: Enter while a line was on its way kept the text, and the next words were typed onto it. The box
	# waits with the button until the line has landed. aipt3: with nobody to hear, it stays open, so a line typed
	# as they left is kept and can still be changed.
	var waiting: bool = not pending.is_empty() and pending.has("say_to")
	box.editable = not waiting
	box.placeholder_text = "Waiting to be heard..." if waiting else \
			("Nobody here to talk to." if ids.is_empty() else "Say something...")
	ui["talk_say"].disabled = talk_to < 0 or not pending.is_empty()
	var chip: OptionButton = ui["talk_chip"]
	var price := int(v.get("food_price", 0))
	chip.set_item_text(2, "Buy food for %d coin" % price)
	chip.set_item_disabled(2, int(v.get("coin", 0)) < price)  # greyed when the coin is short
	if chip.selected == 2 and int(v.get("coin", 0)) < price:
		chip.select(0)
	chip.disabled = talk_to < 0 or waiting


func _say() -> void:
	if game:
		_say_game()
		return
	var box: LineEdit = ui["talk_line"]
	var text := str(box.text).strip_edges()
	if text == "":
		return
	_refresh_talk()
	var why := talk.unsent(hearers(), names, roles, not pending.is_empty())
	if why != "":
		# aipt3: Say with nobody to hear (they had left, or the timetable had moved you) did nothing and said nothing,
		# and the next words were typed into the old line. Now the log says so, and the kept line is selected whole,
		# so typing replaces it and Say still sends it as it is.
		_append(ui["feed"], "[color=#e07070]%s[/color]\n" % why)
		box.select_all_on_focus = true
		box.release_focus()  # a focused box ignores select_all_on_focus: the next click must focus it anew
		box.select_all()
		return
	var t := talk_to
	var held := talk.hold_back(text, t, names, Time.get_ticks_msec(), int(client.me.get("id", -1)))
	if held != "":  # C1 (67's AI playtest): a line addressed to someone else waits; Say again sends it as it is
		_append(ui["feed"], "[color=#f0c060]%s[/color]\n" % held.replace("[", "[lb]"))
		return
	var chip: OptionButton = ui["talk_chip"]
	var move: String = ["", "asks_food", "wants_to_buy_food"][maxi(0, chip.selected)]
	var price := int(client.view.get("food_price", 0)) if move == "wants_to_buy_food" else -1
	pending = {"id": client.act("say", t, "", text, move, price), "label": "Say to %s" % names.get(t, "#%d" % t),
			"tick": int(client.view["tick"]), "say_to": t}
	asked[t] = move != "" or Words.reads_like_ask(text)
	if convo != null:
		convo.note_sent(t, text, int(client.view["tick"]))
	chip.select(0)  # one ask per line: the next line just talks unless a chip is picked again
	last_said[t] = text
	talked_to[t] = true
	awaiting_reply[t] = Time.get_ticks_msec() / 1000.0
	box.text = ""
	box.select_all_on_focus = false
	_ask_hint()
	_refresh_inhabit()


func _return_line(t: int) -> void:
	## A line that was sent and not heard: back in the box, or, with a newer line there, written out in the log.
	awaiting_reply.erase(t)  # no answer is coming to a line they didn't hear
	if convo != null:
		convo.drop_sent(t)  # the stage's early copy of it goes: it wasn't said
	if not last_said.has(t):
		return
	var box: LineEdit = ui["talk_line"]
	if game:  # the feed's own line has said they didn't hear; the words go back in the chat line if it is empty
		if str(box.text).strip_edges() == "":
			box.text = str(last_said[t])
			_chat_note("Your line is kept: press Enter twice to say it again.")
		else:
			_chat_note("What they didn't hear: \u201c%s\u201d" % str(last_said[t]).replace("[", "[lb]"))
		last_said.erase(t)
		return
	var back := TalkBox.lost(str(box.text), str(last_said[t]), str(names.get(t, "them")))
	if back["returned"]:
		# aipt2 x12: a click put the caret inside the old line and new words went into its middle. The
		# returned line is selected whole, and a click selects it again, so typing replaces it.
		box.text = back["box"]
		box.select_all_on_focus = true
		box.release_focus()  # a focused box ignores select_all_on_focus: the next click must focus it anew
		box.select_all()
		_ask_hint()
	_append(ui["feed"], "[color=#8a93a6]%s[/color]\n" % back["log"])
	last_said.erase(t)


func _lost_lines(evs: Array) -> void:
	## aipt1 fix 4: a line that didn't reach its listener goes back in the box (the log says why). aipt3: with a
	## newer line in the box it used to be dropped; now the log keeps its words.
	for e in evs:
		var d: Dictionary = e.get("data", {})
		if e["kind"] == "receipt" and e.get("actor") != null and int(e["actor"]) == int(client.me["id"]) \
				and str(d.get("action", "")) == "say" and not d.get("ok", false) and d.get("to") != null:
			_return_line(int(d["to"]))


func _answers(evs: Array) -> void:
	## Their words back to you (a reply, or a line they voiced to you): your line to them waits no longer.
	if awaiting_reply.is_empty():
		return
	var me_id := int(client.me.get("id", -1))
	for e in evs:
		if str(e.get("kind", "")) in ["reply", "voiced"] and e.get("actor") != null and awaiting_reply.has(int(e["actor"])) \
				and ConvoStage.involves(e, me_id):
			awaiting_reply.erase(int(e["actor"]))


func _choose(action: String, target: int, place: String, label: String, thing: int = -1, good := "") -> void:
	## A button or a map place: into the plan with "Plan ahead" on, else done now. A yes or no to an ask always
	## goes now: it has a few ticks before your habits answer (aipt1 fix 3).
	if action in Words.OFFER_ACTS:  # deal-1: an offer has two sides to pick first; the Trade panel sends it
		_trade_open(target)
		return
	var planning: bool = ui["ahead"].button_pressed and not action in ["agree", "decline"] and thing < 0
	# C3: a give is armed by its first press whether it would be sent now or lined up in the plan (Review of #150:
	# with Plan ahead on, a queued give went at once, as nothing else was pending)
	if (planning or pending.is_empty()) and Words.needs_confirm(armed, action, target, thing, Time.get_ticks_msec()):
		armed = {"action": action, "target": target, "thing": thing, "at": Time.get_ticks_msec()}
		var price := int(client.view.get("food_price", 0))
		var short: String = (Words.short_for(action, price) if Words.SHORT.has(action) else label) if thing < 0 else label
		if game:
			_chat_note(Words.confirm_line(action, short, str(names.get(target, "them")), price,
					"Press E and pick it again to give it."), Look.WARM)
		else:
			_append(ui["feed"], "[color=#f0c060]%s[/color]\n" % Words.confirm_line(action, short,
					str(names.get(target, "them")), price))
		_refresh_inhabit()
		return
	if planning:  # a thing is acted on now
		armed = {}
		if plan_q.size() < Plan.MAX_STEPS:
			plan_q.append(Plan.step(action, target, place, label))
		_plan_run()
	elif pending.is_empty():
		armed = {}
		pending = {"id": client.act(action, target, place, "", "", -1, thing, null, null, null, good), "label": label, "tick": int(client.view["tick"])}
	_refresh_inhabit()


func _trade_open(t: int) -> void:
	## Open the Trade panel on villager `t`, with nothing picked; -1 closes it.
	trade_to = t
	trade_n = {"give": {}, "want": {}}
	for k in trade_spin:
		for n in trade_spin[k]:
			trade_spin[k][n].set_value_no_signal(0)
	ui["trade_later_on"].set_pressed_no_signal(false)
	_trade_later_clear()
	_refresh_trade()


func _later_room() -> void:
	## contract-1: the villager's answer to a promise arrives in the feed, so the feed keeps at least two lines
	## while the later row is open. The row's room comes from your own plan, folded away until the row closes.
	var open: bool = ui["trade"].visible and ui["trade_later"].visible
	for part in ui["plan_parts"]:
		part.visible = not open
	ui["feed"].custom_minimum_size = Vector2(0, 2 * ui["feed"].get_theme_font("normal_font").get_height(
			ui["feed"].get_theme_font_size("normal_font_size")) + 4 if open else 0)


func _trade_later_clear() -> void:
	trade_later = {"give": {}, "want": {}}
	for k in trade_later_spin:
		for n in trade_later_spin[k]:
			trade_later_spin[k][n].set_value_no_signal(0)


func _trade_later():
	## contract-1: the `later` the act carries (promise_list.later), or null: nothing promised, or a world that
	## holds no promises.
	var due: OptionButton = ui["trade_due"]
	if not ui["trade_later"].visible or due.selected < 0:
		return null
	return Promises.later(Promises.side(trade_later["give"]), Promises.side(trade_later["want"]), due.get_item_id(due.selected))


func _trade_sides() -> Array:
	## [give, want] as the act carries them, from the counts picked and what each of you holds.
	var v: Dictionary = client.view
	return [Offer.side(trade_n["give"], Offer.by_kind(v.get("carried", []))),
			Offer.side(trade_n["want"], Offer.by_kind(Offer.carries(v, trade_to)))]


func _refresh_trade() -> void:
	## The panel follows the view: a count box for food, coin and each kind of thing held, on each side, capped
	## at what the side can hold; the line under them says what Offer will send, or why it can't.
	var box: VBoxContainer = ui["trade"]
	box.visible = trade_to >= 0 and not client.view.is_empty()
	if not box.visible:
		_later_room()
		return
	var v: Dictionary = client.view
	var who := str(names.get(trade_to, "#%d" % trade_to))
	ui["trade_name"].text = "Trade with %s" % who
	var caps := Offer.caps(v, trade_to)
	for k in ["give", "want"]:
		var row: HFlowContainer = ui["trade_" + k]
		var want_names: Array = caps[k].keys()
		if row.get_meta("names", []) != want_names:  # what can be picked changed: new boxes, the counts kept
			row.set_meta("names", want_names)
			for c in row.get_children():
				row.remove_child(c)
				c.queue_free()
			trade_spin[k] = {}
			var lead := Label.new()
			lead.text = "You give:" if k == "give" else "You want:"
			row.add_child(lead)
			for n in want_names:
				var sp := SpinBox.new()
				sp.max_value = int(caps[k][n])
				sp.value = mini(int(trade_n[k].get(n, 0)), int(caps[k][n]))
				sp.suffix = n
				sp.get_line_edit().expand_to_text_length = true  # "0 flower" whole: a longer name hid its count
				sp.select_all_on_focus = true
				sp.value_changed.connect(func(x):
					trade_n[k][n] = int(x)
					_refresh_trade())
				sp.get_line_edit().text_submitted.connect(func(_t): sp.get_line_edit().release_focus())  # Enter: back to the keys
				row.add_child(sp)
				trade_spin[k][n] = sp
		for n in trade_spin[k]:
			var sp: SpinBox = trade_spin[k][n]
			if int(sp.max_value) != int(caps[k][n]):
				sp.max_value = int(caps[k][n])  # a shrinking cap brings the count down with it
			trade_n[k][n] = int(sp.value)
	# contract-1: the later rows, in a world that holds promises; the due times follow the clock, the pick kept
	ui["trade_later_on"].visible = Promises.held(client.welcome.get("verbs", {}).get("act", {}))
	ui["trade_later"].visible = ui["trade_later_on"].visible and ui["trade_later_on"].button_pressed
	_later_room()
	var dues := Promises.dues(int(v["tick"]))
	if ui["trade_later"].visible and dues != trade_dues:
		var due: OptionButton = ui["trade_due"]
		var picked := due.get_item_id(due.selected) if due.selected >= 0 else -1
		trade_dues = dues
		due.clear()
		for t in dues:
			due.add_item(Promises.when(t, int(v["tick"])), t)
		due.select(maxi(0, dues.find(picked)) if not dues.is_empty() else -1)
	var sides := _trade_sides()
	var later = _trade_later()
	var line := Promises.summary(sides[0], sides[1], later, who, int(v["tick"]), kinds)
	var why := ""
	if not Offer.can(v, trade_to):
		why = "%s isn't in reach to trade with right now." % who
	elif line == "":
		why = "Pick what you give, what you want, or both."
	ui["trade_note"].text = why if why != "" else line
	ui["trade_send"].disabled = why != "" or not pending.is_empty()


func _trade_send() -> void:
	var sides := _trade_sides()
	var later = _trade_later()
	if trade_to < 0 or not pending.is_empty() or not Offer.can(client.view, trade_to) \
			or (Offer.empty(sides[0]) and Offer.empty(sides[1]) and later == null):
		return
	var who := str(names.get(trade_to, "#%d" % trade_to))
	pending = {"id": client.act("offer", trade_to, "", "", "", -1, -1, sides[0], sides[1], later),
			"label": Words.action_label("offer", who), "tick": int(client.view["tick"])}
	if not Offer.empty(sides[1]) or later != null:
		offer_out[trade_to] = true  # they answer an offer that asks for something or promises; a gift just moves
	_trade_later_clear()
	for k in trade_spin:  # the next offer starts from nothing
		for n in trade_spin[k]:
			trade_spin[k][n].set_value_no_signal(0)
		trade_n[k] = {}
	_refresh_inhabit()


func can_walk() -> bool:
	## Whether this world's engine takes `walk` (walk-1): the welcome lists the tiles it may name.
	return client != null and client.scope == "inhabitant" and client.welcome.get("verbs", {}).get("act", {}).has("to")


func me_tiles() -> Vector2:
	## Where your body is drawn, in tiles: where the keys have walked it, else where the engine has it.
	if walking:
		return walk_pos
	return glide if game and glide_set else Vector2(client.view["pos"][0], client.view["pos"][1])


func _walk_keys(delta: float) -> void:
	## walk-1: W A S D or the arrows walk your body. The engine holds where it stands and moves it at most
	## `walk` tiles a tick; between ticks the body is drawn where the keys took it, at that same speed, and the
	## tile is sent as a `walk`. When the keys are let go and every walk is answered, the engine's tile is drawn.
	var v: Dictionary = client.view
	if v.is_empty() or not can_walk():
		return
	var engine := Vector2(v["pos"][0], v["pos"][1])
	var dir := Vector2i.ZERO
	if not typing() and not v.get("asleep", true) and not client.paused and not _overlay_open():
		dir.x = int(Input.is_physical_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT)) \
				- int(Input.is_physical_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT))
		dir.y = int(Input.is_physical_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN)) \
				- int(Input.is_physical_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP))
	var now := Time.get_ticks_msec() / 1000.0
	var per_tick := int(client.welcome["world"]["map"]["walk"])
	if nav != null:  # slice C: a key takes the body back from a click's walk; with no key, the click walks it
		if dir != Vector2i.ZERO:
			nav.cancel()
			_stall_walk = -99
			_source_walk = {}
			if convo.visible:
				convo.close()
		elif nav.active() and not typing() and not v.get("asleep", true) and not client.paused and not _overlay_open():
			var here := Keys.tile(walk_pos if walking else engine)
			nav.follow(_spots(hearers() + v.get("seen", []).map(func(p): return int(p["id"]))))
			var got: Dictionary = nav.arrived(here, hearers(), v.get("things", []), v.has("stall"))
			if got.is_empty():
				dir = nav.step_dir(here)
			else:
				nav.cancel()
				_nav_arrived(got)
		var at := Keys.tile(walk_pos if walking else engine)
		if walking and at != _step_tile and dir != Vector2i.ZERO:
			sfx.play("step")
		_step_tile = at
	var stride := Keys.world_stride(client.welcome)
	var tiles_s := Keys.walk_speed(per_tick, client.tps, stride, game, Game.WALK_TILES_S)
	var bounds: Array = client.welcome["verbs"]["act"]["to"]
	if dir != Vector2i.ZERO:
		if brief_open:
			_brief_set(false)
		_walk_stop = null
		if not walking:
			walking = true
			walk_pos = glide if (game and glide_set and glide.distance_to(engine) <= 4.0) else engine
			_walk_start = Keys.tile(walk_pos)
			walk_at = -99.0  # from rest, the first tile goes the moment the body reaches it
		_walk_dir = dir
		e_items = []
		# the clean view walks at a person's pace on its close-up map, even in a slow world: a walk lands at once
		# (time-1a) and the world keeps a tick a second while you act (E3), so the engine always follows
		walk_pos = Keys.step(walk_pos, dir, tiles_s * delta, bounds)
		if absf(walk_pos.x - engine.x) + absf(walk_pos.y - engine.y) > 2.5 * per_tick:
			walk_pos = engine  # the engine fell far behind what the screen showed: its tile stands
		_walk_want()
		if client.walk_want != null and now - walk_at >= (Keys.PULL_SEND_S if game else Keys.SEND_S):
			client.flush_walk()
			walk_at = now
	elif walking:
		if _walk_stop == null:
			_walk_stop = Keys.stop_tile(walk_pos, _walk_start, _walk_dir, bounds)
			var last = client.walk_sent if client.walk_sent != null else Keys.tile(engine)
			if _walk_stop != last:
				client.walk_want = _walk_stop
				client.flush_walk()
				walk_at = now
		var stop_v := Vector2(_walk_stop)
		walk_pos = walk_pos.move_toward(stop_v, maxf(tiles_s * 1.15, 6.0) * delta)
		if walk_pos.distance_to(stop_v) <= 0.01 and client.walks.is_empty():
			walk_pos = stop_v
			glide = stop_v
			walking = false  # every step is answered and eased onto its tile
			_walk_stop = null
			client.walk_sent = null


func _walk_want() -> void:
	var t := Keys.tile(walk_pos)
	var last = client.walk_sent if client.walk_sent != null else Keys.tile(Vector2(client.view["pos"][0], client.view["pos"][1]))
	client.walk_want = t if t != last else null


func _walk_lines(evs: Array) -> void:
	## A line when a walk takes you into a place or out of one, and the reason when the engine refuses a step.
	for e in evs:
		if e.get("actor") == null or int(e["actor"]) != int(client.me["id"]):
			continue
		if e["kind"] == "moved" and e["data"].get("place") != walk_place:
			walk_place = e["data"].get("place")
			_append(ui["feed"], "[color=#8a93a6]%s[/color]  %s\n" % [Words.clock(int(e["tick"]), client.ticks_per_day()).split(", ")[1],
					"You walk into %s." % Words.place(walk_place, client.me) if walk_place != null else "You step out into the open."])
		elif e["kind"] in ["arrive", "activity"] and e["data"].get("place") != null:
			walk_place = e["data"]["place"] if int(e["data"].get("arrive", e["tick"])) == int(e["tick"]) else null
		elif e["kind"] == "receipt" and str(e["data"].get("action", "")) == "walk" and not e["data"].get("ok", false):
			if nav != null:
				nav.cancel()  # a click's walk stops where the engine stopped it
			_stall_walk = -99
			_source_walk = {}
			_walk_stop = null
			walking = false  # asleep, or bedtime: the engine has the body
			client.walk_want = null
			client.walk_sent = null


func _on_rest(m: Dictionary) -> void:
	## P2-A: the server's word that a rest began (the map dims and says the night passes: rest_shade, rest_line) or
	## ended, with one line in the chat for how.
	if m.get("rest") is Dictionary:
		e_items = []
		return
	var line := Game.rest_end_line(str(m.get("why", "")), last_tick_evs, int(client.me.get("id", -1)))
	if line != "":
		_chat_note(line)


func _on_rest_refused(why: String) -> void:
	_chat_note(Game.rest_refusal_line(why), Look.BAD)


func rest_shade() -> float:
	## How dark the map is drawn over while the night passes (0 otherwise).
	return Game.REST_DIM if client.resting else 0.0


func rest_line() -> String:
	return Game.REST_LINE if client.resting else ""


func _e_key() -> void:
	## E: what can be done here, with whoever stands nearest and at this place, picked with 1 to 9.
	if brief_open:
		_brief_set(false)
	e_head = ""
	e_sofar = ""
	deal = {}
	if not e_items.is_empty():
		e_items = []
		return
	if game:
		if stall != null and stall.is_open():
			stall.close()
		# a deal goes to whoever a typed line would go to now: the nearest in earshot, or the one your line names
		var to: int = int(aim_now.get("to", -1)) if str(aim_now.get("how", "")) == "say" else near_to
		e_items = Game.items(client.view, near_to, names, to, roles, goods_tbl, not words_only, source_tbl,
				client.supports_act_field("for"))
		var nudge := market_nudge(client.view, goods_tbl, client.supports_act_field("count"), _market_nudged)
		if nudge != "":  # Engine 157 (C-EI): once a market visit, the food you can spare leads; it opens the stall page
			_market_nudged = true
			e_items.push_front({"label": nudge, "action": "stall", "target": -1, "nudge": true})
			e_items = e_items.slice(0, 9)
		if not NoticeBoard.civic_of(client.view).is_empty():  # Aorangi Wave B (03 §2.2): the chest's reading, at the plaza
			e_items = Game.with_board(e_items)
		if not client.resting and Game.rest_ok(client.view, client.me, client.rest_offer, client.ticks_per_day()):
			e_items = Game.with_rest(e_items)  # P2-A: at home by night, where the world offers it; last, out of the way
		if e_items.is_empty():
			_chat_note("Nothing to pick up or use here." if words_only else "Nothing to pick up, hand over or use here.")
		return
	e_items = Keys.items(client.view, reach, names, hearers().has(reach))


static func market_nudge(v: Dictionary, tbl, takes_count: bool, nudged: bool) -> String:
	## Engine 157 (P1-4, C-EI): what the E list leads with at the market while you hold food to spare
	## (stall_ui.market_surplus_nudge: "Sell your spare food (5)"), once a visit (`nudged`: it led already). Only where
	## the server takes sell_food's `count` and the stall page that sells it can open (view.stall, a goods table):
	## picking it opens that page, and never sells by itself. "" otherwise.
	if nudged or not takes_count or not v.get("stall") is Dictionary or tbl == null or tbl.is_empty():
		return ""
	return StallUI.market_surplus_nudge(v)


func _e_pick(i: int) -> void:
	if i < 0 or i >= e_items.size():
		return
	var it: Dictionary = e_items[i]
	e_items = []
	if game and (it["action"] == "offer" or it.has("set") or it.has("send")):
		_deal_pick(it)
	elif it["action"] == "talk":
		_talk_with(int(it["target"]))
	elif it["action"] == "stall":
		stall.open()  # slice B: the goods stall's page
	elif it["action"] == "notice_board":
		_read_board()
	elif it["action"] == "rest_night":
		client.rest()  # P2-A: the server's status starts it (_on_rest), or its cant_rest says why not
	elif it["action"] == "work_at":
		_choose_work_at(int(it.get("source", -1)), str(it.get("label", "Work here")),
				int(it["for"]) if typeof(it.get("for")) in [TYPE_INT, TYPE_FLOAT] else -1)
	else:
		_choose(it["action"], int(it["target"]), "", it["label"], int(it.get("thing", -1)), str(it.get("good", "")))


func _deal_pick(it: Dictionary) -> void:
	## A pick on the way to a deal: the E list's "Offer ... a deal", then one of its terms, then "Offer it".
	if it.has("send"):
		_deal_send(it["send"])
		return
	if it["action"] == "offer":
		deal = {"to": int(it["target"])}
	else:
		deal.merge(it["set"], true)
	_deal_show()


func _deal_show() -> void:
	## The E list becomes the deal's next pick; it closes with a line in the chat when the deal can't go on.
	if stall != null and stall.is_open():
		stall.close()
	e_items = []
	e_head = ""
	e_sofar = ""
	if deal.is_empty():
		return
	var to := int(deal["to"])
	var who := str(names.get(to, "them"))
	if not Offer.can(client.view, to):
		deal = {}
		_chat_note("%s isn't close enough to deal with now." % who, Look.BAD)
		return
	var held := Promises.held(client.welcome.get("verbs", {}).get("act", {}))
	deal_tick = int(client.view["tick"])
	if Game.deal_lapsed(deal, deal_tick, held):  # the dusk picked has come too near: the time is asked again
		deal.erase("due")
		_chat_note("That dusk is too near to promise now. Pick the time again.", Look.WARM)
	var m := Game.deal_menu(deal, client.view, held, who, goods_tbl)
	if m["items"].is_empty():
		deal = {}
		_chat_note(str(m["note"]), Look.BAD)
		return
	e_head = str(m["head"])
	e_sofar = str(m.get("sofar", ""))
	for x in m["items"]:
		var item: Dictionary = x.duplicate()
		item["action"] = "deal"
		item["target"] = to
		e_items.append(item)


func _deal_back() -> void:
	## Backspace: one pick back; from the deal's first pick, back to the E list.
	if deal.is_empty() or e_items.is_empty():
		return
	if Game.deal_back(deal):
		_deal_show()
	else:
		e_items = []
		_e_key()


func _deal_send(d: Dictionary) -> void:
	## "Offer it": the engine's `offer` act, as the Trade panel sends it. The engine checks it, the villager's
	## nature decides, and what they say comes back in the chat; a refusal comes back with its reason.
	var to := int(d["to"])
	var who := str(names.get(to, "them"))
	if not pending.is_empty():
		_chat_note("Your last act hasn't landed yet. Offer it again in a moment.")
		_deal_show()
		return
	if not Offer.can(client.view, to):
		deal = {}
		_chat_note("%s isn't close enough to deal with now." % who, Look.BAD)
		return
	# judged again as it is sent (review of #172): the terms were picked at an earlier tick, and a dusk that has
	# come too near since goes back to the time's pick and is not sent
	if not Game.deal_ready(d, client.view, Promises.held(client.welcome.get("verbs", {}).get("act", {})), who, goods_tbl):
		deal = d.duplicate()
		_deal_show()
		return
	deal = {}
	var act := Game.deal_act(d)
	pending = {"id": client.act("offer", to, "", "", "", -1, -1, act[0], act[1], act[2]),
			"label": Words.action_label("offer", str(names.get(to, "them"))), "tick": int(client.view["tick"])}
	offer_out[to] = true  # they answer an offer that asks for something or promises


func _talk_with(t: int) -> void:
	## The Talk box on this villager, ready to type. reach-1: someone walking by, too far to hear a line, is
	## called to instead (the server's `hail`): they stop and wait, and you can walk up to them.
	if t >= 0 and not hearers().has(t) and hailable().has(t):
		_choose("hail", t, "", Words.action_label("hail", str(names.get(t, "them"))))
		return
	if t >= 0 and hearers().has(t):
		talk.pick(t)
		_talk_key = ""
		_refresh_talk()
	ui["talk_line"].grab_focus()


func _game_input(ev: InputEvent) -> void:
	## The clean view's keys: Enter or T opens the chat line, E lists what can be done here and 1 to 9 pick from
	## it, Y and N answer whoever asked you for something, the wheel zooms a little. Slice C: M the village map,
	## J or Tab the journal, Esc puts away what is open (a deal's list, the journal or the map, the conversation,
	## the arrival card) and else opens the menu; a click on someone walks up to them and talks, on a thing walks to
	## it, on the ground walks there.
	if sfx != null and (ev is InputEventKey or ev is InputEventMouseButton) and ev.pressed:
		sfx.unlock()
	if client.resting and Game.rest_key(ev):
		client.wake()  # P2-A: any key or click while the night passes gets you up (a held walk key walks too)
		get_viewport().set_input_as_handled()
		return
	if ev is InputEventKey and ev.pressed and not ev.echo and not (ev.ctrl_pressed or ev.meta_pressed or ev.alt_pressed):
		var ask := Game.ask_prompt(client.view)
		var handled := true
		if board != null and board.is_open() and e_items.is_empty() and not _modal() and not journal.visible and not vmap.visible and board.key(ev):
			pass  # Aorangi Wave B: the notice board's page puts itself away on E or Esc, before E's list would open
		elif stall != null and stall.is_open() and e_items.is_empty() and not _modal() and not journal.visible and not vmap.visible and stall.key(ev):
			pass  # slice B: the goods stall's page has the keys it uses (1 to 9, Shift with them, E, Esc)
		elif ev.keycode == KEY_ESCAPE:
			_escape()
		elif _modal():
			handled = ev.physical_keycode in [KEY_M, KEY_J] or ev.keycode == KEY_TAB
			if handled:
				arc.close_menu()
				arc.hide_recap()
				if ev.physical_keycode == KEY_M:
					journal.close_page()
					vmap.toggle()
				else:
					vmap.close()
					journal.toggle()
		elif ev.physical_keycode == KEY_M and vmap != null:
			journal.close_page()
			vmap.toggle()
		elif (ev.physical_keycode == KEY_J or ev.keycode == KEY_TAB) and journal != null:
			vmap.close()
			journal.toggle()
		elif journal != null and (journal.visible or vmap.visible):
			handled = false  # the map or the journal is over the world: its keys wait until it is put away
		elif ev.physical_keycode == KEY_O and deck != null and deck.visible:
			deck.toggle_collapsed()
		elif ev.keycode in [KEY_ENTER, KEY_KP_ENTER] or ev.physical_keycode == KEY_T:
			e_items = []
			_chat_show()
		elif ev.physical_keycode == KEY_E:
			_e_key()
		elif ev.keycode == KEY_BACKSPACE and not e_items.is_empty() and e_head != "":
			_deal_back()
		elif ev.keycode >= KEY_1 and ev.keycode <= KEY_9 and not e_items.is_empty():
			_e_pick(ev.keycode - KEY_1)
		elif convo != null and convo.starter_key(ev, str(ui["talk_line"].text)):
			pass  # Lane 9 slice C: 1 to 3 say a starter on the stage (an E list's picks come first)
		elif brief_on and (ev.physical_keycode == KEY_H or ev.unicode == 63):  # H or ?: the arrival card again, or away
			brief_toggle()
		elif not ask.is_empty() and ev.physical_keycode in [KEY_Y, KEY_N]:
			_answer_ask(ev.physical_keycode == KEY_Y)
		else:
			handled = false
		if handled:
			get_viewport().set_input_as_handled()
	elif ev is InputEventMouseMotion and nav != null:
		var map = get_parent().get("map") if get_parent() != null else null
		var was := hover_id
		hover_id = -1
		hover = {}
		if map != null and not _overlay_open():
			var things: Array = client.view.get("things", [])
			var srcs: Array = client.view.get("sources", [])
			var work_ids: Array = WorkUI.work_at_ids(client.view)
			var p := ClickNav.pick(ev.position, map.frame, int(client.me["id"]), hearers(), things, map.frame.get("goods_stall", Rect2()), srcs)
			hover_id = int(p["id"]) if str(p["kind"]) in ["person", "self"] else -1
			hover = {"kind": str(p["kind"]), "id": int(p["id"]), "pos": ev.position,
					"label": ClickNav.hover_label(p, names, hearers(), hailable(), things, srcs, source_tbl, work_ids)}
		if hover_id != was and hover_id >= 0 and hover_id != int(client.me["id"]):
			print("hover: %d" % hover_id)  # web_convo_smoke.js finds a villager to click by this line
	elif ev is InputEventMouseButton and ev.pressed:
		if ev.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
			zoom = clampf(zoom * (1.1 if ev.button_index == MOUSE_BUTTON_WHEEL_UP else 1.0 / 1.1), Game.ZOOM[0], Game.ZOOM[1])
		elif ev.button_index == MOUSE_BUTTON_LEFT:
			get_viewport().gui_release_focus()  # a click on the map gives the keys back to your feet
			if brief_open:
				_brief_set(false)
			if nav != null and not _modal():
				_click(ev.position)
		get_viewport().set_input_as_handled()


func _modal() -> bool:
	## The menu or the recap is over the world: nothing under it is played.
	return arc != null and (arc.menu_open() or arc.recap_open())


func _overlay_open() -> bool:
	## Any full-screen panel (menu, recap, journal, village map, opening vignette) pauses world walking underneath.
	return _modal() or (journal != null and journal.visible) or (vmap != null and vmap.visible) \
			or (intro != null and intro.is_open())


func _sync_deck_and_intro(recent_evs: Array = []) -> void:
	if not game or client == null or client.me.is_empty() or client.view.is_empty():
		return
	var me_id := int(client.me.get("id", -1))
	if me_id < 0:
		return
	var snap := TaskDeck.make_snap(client.me, client.view, client.seen_events, names,
			client.ticks_per_day(), client.welcome.get("world", {}).get("family", []))
	if _caught_up and deck != null:
		deck.update_from_snap(snap, me_id, recent_evs)
		deck.set_stakes(stakes_text())
	if _caught_up and intro != null and intro_on and (not intro._ever or intro.is_open()):
		if _modal() or (journal != null and journal.visible) or (vmap != null and vmap.visible):
			_intro_held = true  # P0-2: never over the menu, recap, journal, or map; opens once they close
		else:
			_intro_held = false
			intro.populate(snap, me_id)
	_sync_deck_visibility()


func _sync_deck_visibility() -> void:
	if deck == null:
		return
	deck.visible = game and _caught_up and client != null and not client.view.is_empty() \
			and not brief_open and not _overlay_open() \
			and not (stall != null and stall.is_open()) \
			and not (board != null and board.is_open()) \
			and (intro == null or not intro.is_open()) \
			and (dawn == null or not dawn.is_open()) \
			and not _e_list_over_deck()


func _on_menu_closed() -> void:
	## The menu went: a vignette its being open held back (at the catch-up, or since) is filled and opened now, not on
	## the next tick, which a paused world never sends. Deferred, so a pick that closes the menu to open the recap
	## ("Step out") has the recap up first, and the vignette waits on that instead.
	if _intro_held:
		_intro_held = false
		_sync_deck_and_intro.call_deferred([])


func _on_sent(what: String) -> void:
	## Your own act or step went out (live_client.sent): the dawn card fades at the first since it came up.
	if dawn != null:
		dawn.dismiss(what)


func _year() -> Dictionary:
	## welcome.world.year (E156) where it is a year the almanac can read, else {}: no year, no season and no winter
	## said, and none guessed.
	var w = client.welcome.get("world")
	var y = w.get("year") if w is Dictionary else null
	return y if y is Dictionary and Almanac.year_length(y) > 0 else {}


func _family() -> Array:
	var w = client.welcome.get("world")
	return w["family"] if w is Dictionary and w.get("family") is Array else []


func almanac_rows() -> Array:
	## The status plate's almanac rows (03 §2.1), each [text, colour], from what the welcome and the view hold: the
	## season's clause (from two days before winter, with welcome.world.year) in its tone, and from 18:00 the tithe
	## due at midnight on the coin you carry (tithe_text). [] in a world that sends neither (E155).
	var v: Dictionary = client.view
	if not game or v.is_empty() or not typeof(v.get("tick")) in [TYPE_INT, TYPE_FLOAT]:
		return []
	var out := []
	var year := _year()
	if not year.is_empty():
		var c := Almanac.status_clause(Almanac.day_index(int(v["tick"]), client.ticks_per_day()), year)
		if str(c["text"]) != "":
			out.append([str(c["text"]), Almanac.tone_color(str(c["tone"]))])
	var t := tithe_text()
	if t != "":
		out.append([t, Look.MUTED])
	return out


func tithe_text() -> String:
	## "Tithe at midnight: 7 coin" from 18:00 (almanac.tithe_line): the view's own forecast when it sends one
	## (view.tithe {at, coin}, E156), else the engine's formula on welcome.world.tithe's terms and the coin you carry.
	## "" before 18:00, when it would take nothing, for a child or an elder, and in a world with neither.
	var v: Dictionary = client.view
	if v.is_empty():
		return ""
	var pd := client.ticks_per_day()
	var tick := int(v.get("tick", 0))
	var vt = v.get("tithe")
	if vt is Dictionary and typeof(vt.get("coin")) in [TYPE_INT, TYPE_FLOAT]:
		var k := int(vt["coin"])
		if k <= 0 or Almanac._fdiv(posmod(tick, pd) * 1440, pd) < Almanac.FORECAST_MIN:
			return ""
		return "Tithe at midnight: %d coin" % k
	var w = client.welcome.get("world")
	var cfg = w.get("tithe") if w is Dictionary else null
	if not cfg is Dictionary or cfg.is_empty() or not typeof(v.get("coin")) in [TYPE_INT, TYPE_FLOAT]:
		return ""
	return Almanac.tithe_line(int(v["coin"]), str(client.me.get("role", "")), cfg, tick, pd)


func stakes_text() -> String:
	## The deck's stakes line (03 §2.5): from two days before winter until harvest day, the village's custom for the
	## coming harvest (almanac.coming_order, custom_line) and the food you hold. "" with no year (E155), in winter,
	## further from it, and for a child or an elder (no order).
	var v: Dictionary = client.view
	var year := _year()
	if year.is_empty() or v.is_empty() or not typeof(v.get("food")) in [TYPE_INT, TYPE_FLOAT]:
		return ""
	var co := Almanac.coming_order(int(client.me.get("id", -1)), _family(), year,
			Almanac.day_index(int(v.get("tick", 0)), client.ticks_per_day()), str(client.me.get("role", "")))
	if co.is_empty() or int(co["to_winter"]) > 2:
		return ""
	return Almanac.custom_line(int(co["order"]), int(v["food"]), int(co["to_winter"]))


func my_tithes() -> int:
	## Your tithes this year, the client's own sum of your `tithe` events (notice_board.tithes_this_year).
	return NoticeBoard.tithes_this_year(client.seen_events, int(client.me.get("id", -1)), int(client.view.get("tick", 0)),
			_year(), client.ticks_per_day())


func _progress_view(v: Dictionary) -> void:
	## Each view as it comes (the welcome's too): the purse's reading for the chronicle, the chest's reading at the
	## plaza (kept for the Journal), the households' signs as each first shows, the notice board's page following the
	## reading, and the dawn card.
	if v.is_empty() or not typeof(v.get("tick")) in [TYPE_INT, TYPE_FLOAT]:
		return
	var tick := int(v["tick"])
	if typeof(v.get("coin")) in [TYPE_INT, TYPE_FLOAT]:
		purse[tick] = int(v["coin"])
	var civic := NoticeBoard.civic_of(v)
	if not civic.is_empty():
		chest_read = NoticeBoard.reading_of(civic, tick)  # {chest, tick} as ever; Engine 157's granary, float, last_day too
	if str(v.get("place", "")) != "market":
		_market_nudged = false  # Engine 157 (C-EI): the next market visit leads with its spare food again
	var st = v.get("standing")
	if st is Dictionary and st.get("signs") is Array:
		for s in st["signs"]:
			if s is Dictionary and typeof(s.get("event")) in [TYPE_INT, TYPE_FLOAT] and not _sign_ids.has(int(s["event"])):
				_sign_ids[int(s["event"])] = true
				signs_seen.append(s.duplicate(true))
	if board != null and board.is_open():
		board.take_view(board_view(v, _takes_gift()), my_tithes())  # away from the plaza (no reading) it closes
	if dawn != null:
		_sync_dawn_hold(v)  # first, so a card put up under an ask or a page waits from the start (no page sound for it)
		var day: int = dawn.take_view(v, client.ticks_per_day())
		if day >= 0:
			dawn.show_day(day, dawn_lines(day, v))
		if v.get("prices") is Dictionary and (day >= 0 or _dawn_prices.is_empty()):
			_dawn_prices = (v["prices"] as Dictionary).duplicate()


func _sync_right_column() -> void:
	_sync_dawn_hold()
	_sync_deck_visibility()


func _sync_dawn_hold(v = null) -> void:
	## The dawn card waits, unseen, while an ask banner is up (03 §2.5) or a page sits in the right-hand column over
	## its slot (the goods stall's, the notice board's), and comes back with the time it had left when they go
	## (dawn_card.set_ask_up). `v`: the view being taken, else the client's.
	if dawn == null or client == null:
		return
	var view: Dictionary = v if v is Dictionary else client.view
	dawn.set_ask_up(not Game.ask_prompt(view).is_empty() or (stall != null and stall.is_open()) or (board != null and board.is_open()))


func dawn_lines(day: int, v: Dictionary) -> Array:
	## The dawn card's lines for `day` (dawn_card.lines_for) from what this body holds: its events, its promises'
	## book, the stall's prices against the last dawn's, the year (none: no winter line), yesterday's tasks and its
	## household.
	var clauses := []
	for cid in promises:
		clauses.append_array(promises[cid])
	var ctx := {"per_day": client.ticks_per_day(), "tick": int(v.get("tick", 0)), "me": client.me, "family": _family(),
			"tbl": goods_tbl}
	if typeof(v.get("food")) in [TYPE_INT, TYPE_FLOAT]:
		ctx["food"] = int(v["food"])
	var prices := {"was": _dawn_prices, "now": v["prices"]} if v.get("prices") is Dictionary and not _dawn_prices.is_empty() else {}
	if board != null and not board.last_read().is_empty():
		ctx["board_read"] = board.last_read()  # Engine 157 (C-EI): what you read at the board, for its morning line
	return DawnCard.lines_for(day, client.seen_events, int(client.me.get("id", -1)), names, clauses, prices, _year(),
			{"done": tasks_by_day.get(day - 1, [])}, ctx)


func chronicle_now() -> Dictionary:
	## The session's chronicle (chronicle.gd, 01 §7.4): turning points, chapters and their beats, open threads and a
	## row a day, from the events and views this body was sent since it arrived. {} before a view.
	if client == null or client.me.is_empty() or client.view.is_empty():
		return {}
	var v: Dictionary = client.view
	var now := int(v.get("tick", 0))
	var start: int = arc.start_tick if arc != null and arc.start_tick >= 0 else now
	var sick := []
	for p in (v["kin"] if v.get("kin") is Array else []):
		if p is Dictionary and typeof(p.get("id")) in [TYPE_INT, TYPE_FLOAT] \
				and ((p.get("sick") is bool and p["sick"]) or (typeof(p.get("sick")) in [TYPE_INT, TYPE_FLOAT] and int(p["sick"]) > 0)):
			sick.append(int(p["id"]))
	var ctx := {"purse": purse, "me": client.me, "family": _family(), "signs": signs_seen, "sick_kin": sick}
	if typeof(v.get("food")) in [TYPE_INT, TYPE_FLOAT]:
		ctx["food"] = int(v["food"])
	return Chronicle.build(client.seen_events, int(client.me.get("id", -1)), start, now, names, roles, goods_tbl, _year(),
			client.ticks_per_day(), tasks_by_day, ctx)


func _read_board() -> void:
	## The E list's "Read the notice board": its page in the stall page's slot, with your tithes this year. Wave E
	## C-EI: one page at a time on the right, the conversation stage put away too (convo_stage.open puts the board
	## away in turn), so the board's keys 1 to 4 never meet the stage's starters; the view goes along for its tick
	## (last_read) and Engine 157's give chips.
	if board == null:
		return
	if stall != null and stall.is_open():
		stall.close()
	if convo != null and convo.visible:
		convo.close()
	board.open(NoticeBoard.civic_of(client.view), my_tithes(), "", board_view(client.view, _takes_gift()))
	_sync_deck_visibility()


func _takes_gift() -> bool:
	## Engine 157: whether the server takes give_chest's `what` and `count` (its welcome's verbs).
	return client != null and client.supports_act_field("what") and client.supports_act_field("count")


static func board_view(v: Dictionary, takes_gift: bool) -> Dictionary:
	## The view as the notice board is given it: as it came, but without offer.give_chest where the server doesn't
	## take give_chest's `what` and `count`, so no chip is shown that _give_chest would never send.
	if takes_gift or not (v.get("offer") is Dictionary and (v["offer"] as Dictionary).has("give_chest")):
		return v
	var out := v.duplicate()
	var offer: Dictionary = (v["offer"] as Dictionary).duplicate()
	offer.erase("give_chest")
	out["offer"] = offer
	return out


func _map_rect(key: String) -> Rect2:
	## A plate the map drew last frame (map_view's _ask_rect or _e_rect) on the screen, or Rect2() with none.
	var map = get_parent().get("map") if get_parent() != null else null
	var r = map.get(key) if map != null else null
	if not (r is Rect2) or (r as Rect2).size.x <= 0.0:
		return Rect2()
	return (map as CanvasItem).get_global_transform() * (r as Rect2)


func _deck_dodge() -> void:
	## §1.5 #7: the deck starts below the ask's plate wherever the two would meet across the screen. The ask wins:
	## a yes or no waiting on you can't wait, and the deck can.
	if deck != null:
		deck.dodge(_map_rect("_ask_rect"))


func _e_list_over_deck() -> bool:
	## §1.5 #7: the E list at the lower right, open where the deck reaches down (a long list on a short screen,
	## the deck below an ask): the deck gives way while it is open, and what it completes meanwhile waits to be seen.
	if deck == null or e_items.is_empty():
		return false
	var er := _map_rect("_e_rect")
	return er.size.x > 0.0 and er.intersects(deck.get_global_rect())


func _on_intro_dismissed() -> void:
	if nav != null:
		nav.mark_web_focused()  # P0-1: the key or click that put the vignette away gave the page the keys already
	if sfx != null:
		sfx.unlock()
		sfx.play("intro_begin")
	if orient_at < 0.0:
		orient_at = Time.get_ticks_msec() / 1000.0
	_sync_deck_visibility()


func _on_task_completed(_task_id: String, title: String) -> void:
	_want_sound("task_done")  # P0-4b: with the tick's own sounds, of which it outranks the goods'
	if client != null and not client.view.is_empty():  # the day's tasks done, for the next dawn and the chronicle
		var day := Almanac.day_index(int(client.view.get("tick", 0)), client.ticks_per_day())
		if not tasks_by_day.has(day):
			tasks_by_day[day] = []
		tasks_by_day[day].append(title)
	var wmap = get_parent().get("map") if get_parent() != null else null
	var me_id := int(client.me.get("id", -1)) if client != null and not client.me.is_empty() else -1
	if wmap != null and wmap.has_method("spawn_celebrate") and me_id >= 0:
		wmap.spawn_celebrate(me_id)


func _want_sound(name: String) -> void:
	## P0-4b: a sound a batch asks for (a tick's events, its view's counts, the deck's completion, a stroke of
	## work). One plays a beat: the loudest of a frame's by Sfx.RANK, once the handler that asked is done. A
	## direct answer to the player's input (the press's click, a step, a page, the talk's open and close, the
	## vignette's step into the village) plays at once instead.
	if sfx == null or name == "":
		return
	_wanted_sounds.append(name)
	if not _sound_queued:
		_sound_queued = true
		_flush_sound.call_deferred()


func _flush_sound() -> void:
	_sound_queued = false
	var pick := Sfx.loudest(_wanted_sounds)
	_wanted_sounds.clear()
	if pick != "" and sfx != null:
		sfx.play(pick)


func _on_task_focus(target: Dictionary) -> void:
	if client == null or client.view.is_empty() or _overlay_open():
		return
	_source_walk = {}
	var aid := int(target.get("agent_id", -1))
	var place := str(target.get("place", ""))
	if aid >= 0 and hearers().has(aid) and convo != null:
		convo.open(aid, false)
		return
	if aid >= 0 and can_walk() and nav != null and client.view.get("asleep", true) == false:
		var all_ids := hearers()
		for p in client.view.get("seen", []):
			if p is Dictionary and p.get("id") != null:
				all_ids.append(int(p["id"]))
		var spots := _spots(all_ids)
		if spots.has(aid):
			var pt: Vector2 = spots[aid]
			nav.set_goal({"kind": "person", "id": aid, "tile": Vector2i(roundi(pt.x), roundi(pt.y))})
			return
	if aid < 0 and place != "" and client.view.get("place") != null and str(client.view["place"]) == place:
		# §1.5 #3: your work is in sight, so the click walks you to it and starts it
		var src := WorkUI.task_source(client.view, source_tbl, str(client.me.get("role", "")), place, me_tiles())
		if not src.is_empty():
			var sid := int(src["id"])
			var at_it = client.view.get("work")
			if at_it is Dictionary and at_it.get("source") != null and int(at_it["source"]) == sid:
				return  # already working it: the bar on the deck is its progress
			if WorkUI.work_at_ids(client.view).has(sid):
				if nav != null:
					nav.cancel()
				_start_source(sid)
				return
			if can_walk() and nav != null and client.view.get("asleep", true) == false:
				nav.set_goal({"kind": "source", "id": sid, "tile": Vector2i(int(src["pos"][0]), int(src["pos"][1]))})
				return
	if place != "" and vmap != null:
		var lbl := "Find %s" % str(names.get(aid, place.replace("_", " "))).split(" ")[0] \
				if aid >= 0 else place.replace("_", " ")
		vmap.open_pin(place, lbl)


func _check_work_fx(v: Dictionary) -> void:
	if not game:
		return
	var work_info := WorkUI.work_progress(v, source_tbl)
	if work_info.is_empty():
		_last_work_pct = -1
		_last_work_src = -1
		return
	var src := int(work_info.get("source", -1))
	var pct := int(work_info.get("progress", -1))
	if src == _last_work_src and pct > _last_work_pct and _last_work_pct >= 0:
		var wmap = get_parent().get("map") if get_parent() != null else null
		if wmap != null and wmap.has_method("spawn_work_burst"):
			wmap.spawn_work_burst(src, str(work_info.get("kind", "")))
		_want_sound("work_hit")
	_last_work_src = src
	_last_work_pct = pct


func _escape() -> void:
	## Esc puts away one thing, the topmost visible overlay first; with nothing open, the menu.
	if arc == null:  # (never: the clean view builds slice C) as before it
		e_items = []
		if brief_open:
			_brief_set(false)
		return
	if arc.recap_open():
		arc.hide_recap()
	elif arc.menu_open():
		arc.close_menu()
	elif journal.visible or vmap.visible:
		journal.close_page()
		vmap.close()
	elif stall != null and stall.is_open():
		stall.close()
	elif board != null and board.is_open():
		board.close()
	elif not e_items.is_empty():
		e_items = []
		e_head = ""
		e_sofar = ""
		deal = {}
	elif convo.visible:
		convo.close()
	elif brief_open:
		_brief_set(false)
	else:
		arc.toggle_menu()


func _click(at: Vector2) -> void:
	## A click on the map: on someone, walk up to them and talk (the line still waits for Enter); on a thing, walk
	## to it and list what can be done with it; on the ground, walk there. Only where this world takes `walk`.
	_stall_walk = -99
	_source_walk = {}
	var map = get_parent().get("map") if get_parent() != null else null
	if map == null or client.view.get("asleep", true):
		return
	var p := ClickNav.pick(at, map.frame, int(client.me["id"]), hearers(), client.view.get("things", []),
			map.frame.get("goods_stall", Rect2()), client.view.get("sources", []))
	match str(p["kind"]):
		"self":
			nav.cancel()
		"goods_stall":  # slice B: at the market, its page at once; else walk there and it opens as you arrive
			if client.view.has("stall"):
				nav.cancel()
				stall.open()
			elif can_walk():
				nav.set_goal(p)
			else:
				_chat_note("The goods stall is at the market.")
		"source":
			var sid := int(p["id"])
			var work_ids: Array = WorkUI.work_at_ids(client.view)
			var src := _source_by_id(client.view, sid)
			var full_why := full_source_reason(src, source_tbl, str(client.me.get("role", "")))
			if work_ids.has(sid):
				nav.cancel()
				_start_source(sid)
			elif full_why != "" and not works_at(client.view, sid):  # playtest §3.6: refused at the
				# click, with no walk there first (never your own work's source, whose count holds you a tick after you
				# step off, nor your own trade's full one, where you may displace an unheld rule-based side worker)
				_chat_note(WorkUI.refusal_line(src, source_tbl, full_why))
			elif can_walk():
				nav.set_goal(p)
			else:
				_chat_note("Walk closer to work there.")
		"person":
			if can_walk():
				nav.set_goal(p)
			if hearers().has(int(p["id"])):
				hover = {}
				convo.open(int(p["id"]), false)
			elif not can_walk():
				_chat_note("%s is too far off to talk to." % str(names.get(int(p["id"]), "They")))
		_:
			if can_walk():
				nav.set_goal(p)


func _nav_arrived(got: Dictionary) -> void:
	match str(got.get("kind", "")):
		"person":
			if hearers().has(int(got["id"])):
				hover = {}
				convo.open(int(got["id"]), false)  # keys stay with your feet: 1 to 3 start, Enter types, WASD walks away
		"thing":
			_e_for_thing(int(got["id"]))
		"source":
			var sid := int(got["id"])
			if WorkUI.work_at_ids(client.view).has(sid):
				_start_source(sid)
			elif walking or not client.walks.is_empty():
				_source_walk = {"id": sid, "tick": int(client.view.get("tick", 0))}  # wait for the final walk's view
			else:
				_start_source(sid)
		"goods_stall":
			if client.view.has("stall"):
				stall.open()
			else:
				_stall_walk = int(client.view.get("tick", 0))  # the market's view is on its way
		"lost":
			_chat_note("You lost them on the way.")


static func full_source_reason(s: Dictionary, table: Dictionary = {}, role: String = "") -> String:
	## Playtest §3.6: why a source in sight can't be worked from any tile you walk to, by what the view shows now:
	## "nothing left" (its stock is 0) or "no room" (all its room is worked), in work_ui.cant_reason's words and order.
	## When `table` or `role` is passed, a full source returns "" for its own trade (where sim_work._source_available
	## may let you displace an unheld rule-based side worker) or when the role or job is unknown.
	## "" otherwise, where a walk up to it may still let you work it.
	if s.is_empty():
		return ""
	if s.has("stock") and typeof(s.get("stock")) in [TYPE_INT, TYPE_FLOAT] and int(s["stock"]) <= 0:
		return "nothing left"
	if int(s.get("working", 0)) >= maxi(1, int(s.get("room", 1))):
		if not table.is_empty() or role != "":
			var row = table.get(str(s.get("kind", "")), {})
			var job := str(row.get("job", "")) if row is Dictionary else ""
			if role == "" or job == "" or job == role:
				return ""
		return "no room"
	return ""


static func works_at(v: Dictionary, sid: int) -> bool:
	## Whether the view has your own body on its work at source `sid` (view.work, while its work_at holds the body):
	## then you are one of those the source's `working` counts, so it is never full to you.
	var w = v.get("work")
	return w is Dictionary and typeof((w as Dictionary).get("source")) in [TYPE_INT, TYPE_FLOAT] and int(w["source"]) == sid


func _source_by_id(v: Dictionary, sid: int) -> Dictionary:
	for s in v.get("sources", []):
		if s is Dictionary and s.has("id") and int(s["id"]) == sid:
			return s
	return {}


func _take_source_walk(v: Dictionary) -> void:
	if _source_walk.is_empty() or v.is_empty():
		return
	var sid := int(_source_walk["id"])
	var age := int(v.get("tick", 0)) - int(_source_walk["tick"])
	if not pending.is_empty() and age <= 3:
		return
	if WorkUI.work_at_ids(v).has(sid):
		_source_walk = {}
		_start_source(sid)
		return
	var src := _source_by_id(v, sid)
	if WorkUI.cant_reason(src, v) != "not in reach" or (client.walks.is_empty() and client.walk_want == null and age >= 1) or age > 3:
		_source_walk = {}
		_start_source(sid)


func _start_source(sid: int) -> void:
	var src := _source_by_id(client.view, sid)
	if not WorkUI.work_at_ids(client.view).has(sid):  # §1.5 #2: why not, in the hover pill's words
		_chat_note(WorkUI.refusal_line(src, source_tbl, WorkUI.cant_reason(src, client.view)))
		return
	_choose_work_at(sid, WorkUI.source_verb(src, source_tbl) if not src.is_empty() else "Work here")


func _answer_ask(yes: bool, from := -1) -> void:
	## Y or N, or a chip: yes or no to the ask waiting on you (from `from`, or the soonest).
	var ask := Game.ask_prompt(client.view)
	var who := int(ask.get("from", -1)) if from < 0 else from
	if who < 0 or not client.view.get("asks", []).any(func(q): return int(q["from"]) == who):
		return
	var act := "agree" if yes else "decline"
	_choose(act, who, "", Words.action_label(act, str(names.get(who, "them"))))


func _e_for_thing(id: int) -> void:
	## The E list on one thing: what the server lets you do with it now (use, put down, hand to someone).
	if stall != null and stall.is_open():
		stall.close()
	e_head = ""
	e_sofar = ""
	deal = {}
	e_items = Words.thing_items(client.view, names).filter(func(x):
		return int(x.get("thing", -1)) == id and not (words_only and str(x.get("action", "")) == "hand"))
	if e_items.is_empty():
		_chat_note("Nothing to do with that here.")


func unhandled_input(ev: InputEvent) -> void:
	if game:
		if sfx != null and (ev is InputEventKey or ev is InputEventMouseButton) and ev.pressed:
			sfx.unlock()
		if intro != null and intro.is_open():
			if intro.handle_key(ev):
				get_viewport().set_input_as_handled()
			return
		if nav != null and ev is InputEventKey and ev.pressed:
			nav.consume_web_focus(OS.has_feature("web"))  # a key came, so the page has the keys: the first click walks
		if nav != null and ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT \
				and nav.consume_web_focus(OS.has_feature("web")):
			sfx.unlock()  # a browser's first press only gives the page the keys and its sound: it walks nowhere
			get_viewport().set_input_as_handled()
			return
		if not client.view.is_empty():
			_game_input(ev)
		return
	if ev is InputEventKey and ev.pressed and not ev.echo \
			and not (ev.ctrl_pressed or ev.meta_pressed or ev.alt_pressed) and can_walk():
		var handled := true
		if ev.physical_keycode == KEY_E:
			_e_key()
		elif ev.keycode == KEY_ESCAPE:
			e_items = []
		elif ev.physical_keycode == KEY_T or ev.keycode in [KEY_ENTER, KEY_KP_ENTER]:
			e_items = []
			_talk_with(reach)
		elif ev.keycode >= KEY_1 and ev.keycode <= KEY_9 and not e_items.is_empty():
			_e_pick(ev.keycode - KEY_1)
		else:
			handled = false
		if handled:
			get_viewport().set_input_as_handled()
			return
	if not (ev is InputEventMouseButton) or not ev.pressed:
		return
	if ev.position.x >= map_w:
		return
	if ev.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:  # V4: zoom the map
		zoom = clampf(zoom * (1.15 if ev.button_index == MOUSE_BUTTON_WHEEL_UP else 1.0 / 1.15), 1.0, 4.0)
		get_viewport().set_input_as_handled()
		return
	if ev.button_index != MOUSE_BUTTON_LEFT:
		return
	get_viewport().gui_release_focus()  # a click on the map leaves the Talk box, so the keys walk again
	e_items = []
	for name in map_rects:
		if map_rects[name].has_point(ev.position):
			_choose("go_to", -1, name, "Go to " + Words.place(name, client.me))
			get_viewport().set_input_as_handled()
			return


static func is_free_body(welcome: Dictionary, events: Array, me_id: int) -> bool:
	## free-body (engine 96): whether this body has no hour and no bedtime. Reads an explicit flag on the welcome
	## (if the server sends one) or a wake event for `me_id` carrying `free`.
	var w = welcome.get("world", {})
	if w is Dictionary and bool(w.get("free", false)):
		return true
	if bool(welcome.get("free", false)):
		return true
	var stakes = welcome.get("stakes", {})
	if stakes is Dictionary:
		var hold = stakes.get("hold", {})
		if hold is Dictionary and bool(hold.get("free", false)):
			return true
	for e in events:
		if str(e.get("kind", "")) == "wake" and e.get("actor") != null and int(e["actor"]) == me_id:
			var d = e.get("data", {})
			if d is Dictionary and bool(d.get("free", false)):
				return true
	return false


func _refresh_inhabit() -> void:
	var v: Dictionary = client.view
	if v.is_empty():
		return
	if game:  # the clean view draws its status from the view each frame; only the promises' lines are followed
		_refresh_promises()
		return
	var per_day := client.ticks_per_day()
	if trade_once and not v.get("offer", {}).get("offer", []).is_empty():
		trade_once = false
		_trade_open(int(v["offer"]["offer"][0]))
		trade_spin["give"]["coin"].value = 1  # shown, not sent
		trade_spin["want"]["food"].value = 1
		ui["trade_later_on"].button_pressed = true  # the later row too, where the world holds promises
	ui["you"].text = Words.status(v, client.me, per_day, got_past)
	var free_now := is_free_body(client.welcome, client.seen_events, int(client.me.get("id", -1)))
	ui["plan"].text = Words.plan(v, per_day, names, free_now)
	here_at = Keys.tile(me_tiles())
	ui["here"].text = Words.here(v, doing, halts, names, per_day, here_at)
	ui["asked"].text = Words.asks(v, names, 1.0 / maxf(client.tps, 0.001))  # what waits on your answer, if anything
	ui["myplan"].text = Plan.lines(plan_q, plan_state, Words.WHY)
	ui["plan_next"].disabled = plan_state != "hold"
	ui["plan_retry"].disabled = not plan_state.begins_with("failed")
	ui["plan_clear"].disabled = plan_q.is_empty()
	_refresh_promises()
	_rebuild_menu()
	_refresh_talk()
	_refresh_trade()


func _refresh_promises(announce := true) -> void:
	## contract-1: the list follows every event the server has sent this body, each taken in once.
	if client.seen_events.size() < promises_at:  # a new welcome: the events start over
		promises = {}
		promises_at = 0
	for e in client.seen_events.slice(promises_at):
		Promises.take(promises, e, int(client.me["id"]))
	promises_at = client.seen_events.size()
	var now := int(client.view["tick"])
	if announce:
		for line in Promises.due_soon(promises, int(client.me["id"]), names, now, promises_soon):
			_append(ui["feed"], "[color=#8a93a6]%s[/color]  %s\n" % [Words.clock(now, client.ticks_per_day()).split(", ")[1], line])
			if game:
				_chat_add(line)
	var said := Promises.lines(promises, int(client.me["id"]), names, now, client.me)
	ui["promises"].visible = not said.is_empty()  # shown while a promise stands, a broken word is unmended, or one was kept today
	ui["promises_head"].visible = not said.is_empty()
	ui["promises"].text = "\n".join(said)


func _rebuild_menu() -> void:
	## The menu is the server's offer for this view, rebuilt only when it or the pending act changes.
	var v: Dictionary = client.view
	var items := LiveClient.menu(v)
	var cooling := int(v["tick"]) < int(v["cooldown_until"])
	var ahead: bool = ui["ahead"].button_pressed
	var things := Words.thing_items(v, names)  # things-1: what the offer lets you do with a thing
	# hold-2: a person's row and their Things button keep their place while that person stays, and someone
	# arriving goes to the end (they were in id order, so an arrival pushed every later row down under the pointer)
	# C1: and while the pointer is on the list, someone who left keeps their row too, greyed, until it moves off
	row_order = Keys.held(row_order, (items + things).map(func(x): return int(x["target"])).filter(func(t): return t >= 0),
			menu_hover)
	items = Keys.by_order(items, row_order)
	things = Keys.by_order(things, row_order)
	# relay playtest (fault A): "Buy food at the market" appeared above "Go to the market" on arriving, under a
	# pointer already on its way to another button. Each action that names nobody now has a row of its own for
	# good, greyed while the server doesn't offer it; only an offered one can be pressed.
	act_rows = Keys.slots(act_rows, items.filter(func(x): return int(x["target"]) < 0).map(func(x): return x["action"]),
			client.welcome.get("verbs", {}).get("act", {}).get("action", []).filter(func(a): return a in Plan.ANYWHERE))
	var key := JSON.stringify([items, pending.get("id"), cooling, v.get("asks", []), ahead, things, act_rows, row_order,
			menu_hover, armed, thing_slots])
	if key == _menu_key:
		return
	_menu_key = key
	var box: VBoxContainer = ui["menu"]
	for c in box.get_children():
		c.queue_free()
	for c in ui["answers"].get_children():
		c.queue_free()
	if ahead:  # planning: the acts that name nobody can be lined up from anywhere; the engine checks each when it comes up
		var row := HFlowContainer.new()
		var lab := Label.new()
		lab.text = "Plan from anywhere:"
		row.add_child(lab)
		for act in Plan.ANYWHERE:
			var pb := Button.new()
			pb.text = Words.action_label(act, "")
			pb.pressed.connect(_choose.bind(act, -1, "", Words.action_label(act, "")))
			row.add_child(pb)
		box.add_child(row)
		var hint := Label.new()
		hint.text = "Click a place on the map to walk there."
		box.add_child(hint)
	var present := Words.near(v)
	var offered := {}  # the actions that name nobody, as the server offers them now
	for it in items:
		if int(it["target"]) < 0 and Words.shown(it, present):
			offered[it["action"]] = it
	for act in act_rows:  # every one in its own row, offered or not: nothing above a button comes or goes
		var ab := Button.new()
		ab.text = Words.action_label(act, "")
		ab.alignment = HORIZONTAL_ALIGNMENT_LEFT
		ab.disabled = not offered.has(act) or (not pending.is_empty() and not ahead)
		if not offered.has(act):
			ab.tooltip_text = "Not something you can do right now."
		elif cooling and act in Words.RATED and not ahead:
			ab.disabled = true
			ab.tooltip_text = "Too soon after your last ask or purchase."
		ab.pressed.connect(_choose.bind(act, -1, "", ab.text))
		box.add_child(ab)
	# C1: the Things buttons hold their slots too while the pointer is on the list; one gone is greyed in place
	var thing_now := {}
	for it in things:
		thing_now[JSON.stringify([it["action"], int(it["target"]), int(it["thing"])])] = it
	for k in thing_now:
		thing_seen[k] = thing_now[k]["label"]
	thing_slots = Keys.held(thing_slots, thing_now.keys(), menu_hover)
	for k in thing_seen.keys():
		if not thing_slots.has(k):
			thing_seen.erase(k)
	if not thing_slots.is_empty():  # things-1: a row for what lies in reach or is in your hands, under the fixed rows
		var trow := HFlowContainer.new()
		var tlab := Label.new()
		tlab.text = "Things:"
		trow.add_child(tlab)
		for k in thing_slots:
			var tb := Button.new()
			tb.text = thing_seen[k]
			if not thing_now.has(k):
				tb.disabled = true
				tb.tooltip_text = "Not something you can do right now."
			else:
				var it: Dictionary = thing_now[k]
				tb.disabled = not pending.is_empty()
				if str(armed.get("action", "")) == it["action"] and int(armed.get("thing", -1)) == int(it["thing"]) \
						and int(armed.get("target", -2)) == int(it["target"]):
					tb.add_theme_color_override("font_color", Color(0.94, 0.75, 0.38))  # C3: armed, press again
					tb.tooltip_text = "Press again to give."
				tb.pressed.connect(_choose.bind(it["action"], int(it["target"]), "", it["label"], int(it["thing"])))
			trow.add_child(tb)
		box.add_child(trow)
	if items.is_empty() and things.is_empty():
		var l := Label.new()
		l.text = "Nothing to do while asleep." if v["asleep"] else "Nothing to choose right now."
		box.add_child(l)
	var rows := {}  # one row of short buttons per person; the actions that name nobody come first
	# Who's waiting on your answer has their yes and no in a row of their own at the top (below). Their ordinary
	# row stays where it was (hold-2): moving it first pushed every other row down as the ask arrived.
	var offer_of := {}  # villager id -> {action: its item}, as the server offers them now
	for it in items:
		var t := int(it["target"])
		if t < 0 or not Words.shown(it, present):
			continue  # one that names nobody has its fixed row above
		if it["action"] in ["agree", "decline"]:  # the answer to an ask: its own row at the top (aipt1 fix 1)
			var ab := Button.new()
			ab.text = Words.SHORT.get(it["action"], it["action"])
			ab.disabled = not pending.is_empty()  # never queued behind a plan: it goes now (aipt1 fix 3)
			ab.pressed.connect(_choose.bind(it["action"], t, "", Words.action_label(it["action"], names.get(t, "#%d" % t))))
			if not rows.has("answer%d" % t):
				var who := Label.new()
				who.text = "Answer %s:" % names.get(t, "#%d" % t)
				who.add_theme_color_override("font_color", Color(0.94, 0.75, 0.38))
				rows["answer%d" % t] = HFlowContainer.new()
				rows["answer%d" % t].add_child(who)
				ui["answers"].add_child(rows["answer%d" % t])
			ab.add_theme_color_override("font_color", Color(0.94, 0.75, 0.38))
			rows["answer%d" % t].add_child(ab)
			continue
		if not offer_of.has(t):
			offer_of[t] = {}
		offer_of[t][it["action"]] = it
	# C1: each person's buttons sit in slots that don't move while the pointer is on the list: one the server
	# stopped offering stays where it was, greyed (in 62's AI playtest "ask for food" went and "give a coin" slid
	# under the pointer, and 3 coin went to the wrong villager). Off the list, the row closes up.
	for t in row_slots.keys():
		if not row_order.has(t):
			row_slots.erase(t)
	for t in row_order:
		var now: Dictionary = offer_of.get(t, {})
		row_slots[t] = Keys.held(row_slots.get(t, []), now.keys(), menu_hover)
		if row_slots[t].is_empty():
			continue  # a Things button alone names them
		var who := Label.new()
		var tags := [roles.get(t, "")] if roles.get(t, "") != "" else []
		if present.get(t, false):
			tags.append("family")
		who.text = names.get(t, "#%d" % t) + (" (%s)" % ", ".join(tags) if not tags.is_empty() else "") + ":"
		rows[t] = HFlowContainer.new()
		rows[t].add_child(who)
		box.add_child(rows[t])
		for act in row_slots[t]:
			var b := Button.new()
			b.text = Words.short_for(act, int(v.get("food_price", 0)))
			var label := Words.action_label(act, names.get(t, "#%d" % t))
			if not now.has(act):
				b.disabled = true
				b.tooltip_text = "Not something you can do right now."
			else:
				b.disabled = not pending.is_empty() and not ahead
				if cooling and act in Words.RATED and not ahead:
					b.disabled = true
					b.tooltip_text = "Too soon after your last ask or purchase."
				if str(armed.get("action", "")) == act and int(armed.get("target", -2)) == t:
					b.add_theme_color_override("font_color", Color(0.94, 0.75, 0.38))  # C3: armed, press again to give
					b.tooltip_text = "Press again to give."
				b.pressed.connect(_choose.bind(act, t, "", label))
			rows[t].add_child(b)


func _wait_text() -> String:
	var left := 0.0 if client.paused else maxf(0.0, 1.0 / client.tps - (Time.get_ticks_msec() - client.tick_wall) / 1000.0)
	var next := "the world is paused" if client.paused else "next tick in %ds" % ceili(left)
	if not pending.is_empty():
		return "Sent: %s. It happens on the next tick (%s)." % [pending["label"], next]
	return "Each tick is 10 minutes of village time; %s. One action per tick." % next
