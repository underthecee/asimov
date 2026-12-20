# asiimov Godot client

2026-11-09. Block B10, Track A, PR 2. Godot 4.3-stable, GDScript only. The client draws and sends intents.
The Python engine is the only source of truth, over protocol 3 (`plan/client-protocol.md`).

    python -m asiimov.live --out runs/live --agents 25 --tps 2 --things   # the live world, with things in it
    godot --path client/godot -- --url ws://127.0.0.1:8765/           # live client
    godot --path client/godot -- --log runs/demo/events.jsonl         # a recorded log, with a scrubber
    xvfb-run -a godot --path client/godot --rendering-driver opengl3 -- --log LOG --at 230 --screenshot out.png
    python client/godot/tools/make_playback.py runs/demo runs/demo/playback.json.gz   # a playback pack (G7)
    godot --path client/godot -- --log runs/demo/playback.json.gz     # the same world with holdings; click a place

## Playing as a villager: the clean view (2026-12-07)

    godot --path client/godot -- --url ws://127.0.0.1:8765/ --inhabit 29            # full screen (F11, or --windowed 1, for a window)
    godot --path client/godot -- --url ws://127.0.0.1:8765/ --inhabit 29 --panels 1 # the panels below instead

`--inhabit` opens the clean view: the map fills the screen around your body, drawn close up, 13 tiles from top to
foot, which is what a body sees in the open (worldmap.SEE each way); past what it can see the map dims. It shows
only what the server sent that villager. There are no panels, no buttons and no lists (2026-12-19): **talk is
typed** and **the world is clicked**. One grammar, as in Stardew Valley (2026-12-20), and no E menu or number key
anywhere: **WASD / Click** move, **Click / Space** act & talk, **Enter** talk, **M** map, **J** journal, **Esc**
close / menu (the Esc menu's `session_arc.KEYS_TEXT`, the keys' plate and the start page's Controls drawer say it so).

- **WASD** walks (the arrows too), at 5 tiles a second at most (the engine allows more, so it always follows).
- **Enter or T** opens the chat line. A line goes to **whoever stands nearest** among those who can hear you (the
  one with the breathing ring at their feet and their full name over their head; the engine's own reach: at your
  place, or within a tile in the open). A line that
  **speaks to someone by name** ("Vori, ...", "hey Vori!", "..., Vori?") goes to that one if they can hear,
  wherever they stand. The chat line says whom before you send. Someone named who is walking by in sight is called
  out to and stops; someone named who is out of earshot gets nothing, and neither does anyone else: the line is
  kept. A line still has one listener, as the engine has it (`sim_talk.py` `_say`); talk about someone ("Vori stole
  my bread") is not talk to them.
- **The chat**, lower left, shows what was said to you and by you, other people's talk from within 4 tiles, what
  changed hands, promises made, kept and broken, and why something of yours didn't work. It fades after a while;
  Enter brings it back. Words also show over their speakers: a bubble with the speaker's first name, warm when
  it is to you, three lines at most for other people's talk, and only a small mark over talk further off than 4 tiles.
- **A click** does what the thing under the pointer is for (`click_nav.gd`, `ctl_inhabitant.gd` `_click`; the pill by
  the pointer always says the act, from afar too: "Click to cut wood", "Click to walk & talk · Ari"). On someone in
  earshot, their conversation opens with its line ready to type and you walk up to them; someone walking by is called
  to and stops while you walk up. On a work source (a field plot or a tree), you walk up beside it and work it. On a
  thing (in a `--things` world: a flower or a berry bush in the woods, your bench at work, the stall at the market,
  your bed at home; `asiimov/things.py`), you walk up to it and pick it up or use it, as the server offers: at your
  bench you work, and your bed at home by night rests you until morning. On the goods stall or the notice board at the
  plaza, its page opens: a Stardew shop, whose buys, sales and gifts are clicked, and which Esc or a click off it puts
  away (that click doing what it was on). On the ground, you walk there. The well and the buildings are scenery (a
  click there only walks you there), and wood and the other goods are counts in your pockets, not things. A thing in
  the pockets strip is put down or used by a click. Nothing is handed to someone by a click: a give, a trade or a deal
  is said.
- **Space** is the click for what is already in reach (`ctl_inhabitant.gd` `_space_act`, `click_nav.gd`
  `nearby_target`): work the server offers from where you stand, else a thing beside you that has an act, else the
  goods stall's or the notice board's page at its place, else the conversation with whoever nearest can hear you.
  With nothing in reach, or while you type or a page, the talk, the map, the journal or the menu is up, it does
  nothing.
- **The conversation** (`convo_stage.gd`) is the villager's portrait and name, the promises between you, the
  thread of what passed between you and the line to type in: Enter says it, and one Esc closes the conversation
  (and stops a walk up to them), whether the line has the keys or not. While you type, the line's end says so
  ("Enter to send · Esc to close"). There is nothing to press on it. An ask shows in the thread and the chat; you
  answer it in words ("yes, take two", "not now").
- The top left says who you are, the time, what you carry and what your body needs. A count that changes turns
  green or red for a moment, and "+1 food" rises beside your body. The bottom left shows the keys: WASD walk, Space
  act, Enter talk, M the village map, J the journal (in two rows on a screen under 900 wide, so the pockets strip
  keeps its room beside them). Esc opens the menu. While the talk is up the pockets strip is put away, so a sick
  body's remedy is said to wait for the talk to close, not to be clicked.

**The look** is one small kit, `scripts/game_look.gd`: a dark plate under everything the client says and cream
paper under everything a person says, with one set of colours and two text sizes. Its header says what it follows
and why (text always on a backing that clears 4.5:1, names and words drawn at the person and not in a corner,
short eases instead of cuts, nothing told by colour alone); `tests/test_game.gd` holds every colour pair to the
contrast ratio. People get a skin tone, hair and hair style from their id (`art.gd` `person`), so a crowd is not
one face; a child is smaller and an elder grey, from the server's `role`. The close-up's ground is calmer than
the panels' (`soft_*` tiles) so people and words read over it. All art is drawn by `tools/make_art.py`.

Left off the screen: the action menu and its E list, the plan queue, the Trade panel and the Promises list, the
"ask for" chips, starter lines, deal steps and suggestion cards (a world started with `--sandbox` gives on plain
words). `--panels 1` shows the panels, and the AI playtest harness (`scripts/aiplay.py`) launches with it.

`scripts/game_rules.gd` holds the rules (whom a line is for, the chat's lines, the status line, which talk is shown
in words), `ctl_inhabitant.gd` the state and the chat's widgets, and `map_view.gd` (`_draw_game`
and the `_draw_game_*` it calls) the drawing. The panels
are still built and kept hidden, so the lines they would show are still followed. `tests/test_game.gd` checks the
rules; `tests/test_game_live.gd` says a line in the real client to the nearest villager and to a named one, against
a live world, and with `--shots DIR` under a display saves a frame of each step.

## In a browser

    python3 scripts/build_web.py                                                      # export the Web preset (no bundled world) for live play
    python3 scripts/web_play.py --launch --out runs/web-play --agents 100 --sandbox   # serve that build and a live world on one origin, the socket at /ws

A web build reads its arguments from the page's address (`scripts/web_args.gd`): `?inhabit=N` plays villager N,
`?panels=1` shows the panels, `?ui-scale=S` sizes everything, `?live=1` joins as god. A live web launch always
joins the page's own host at `/ws` (`wss://` on https). Only `live`, `inhabit`, `panels` and `ui-scale` are read;
a url, a token, a log or a screenshot never comes from a link. A page with no query behaves as before (the bundled world,
if any). A bad address, or a page with nothing to play, shows one line saying so. When the connection ends, the
bottom line says why in words (`scripts/conn_words.gd`: someone else is playing, an invite is needed, the server
went away...) and R reloads the page. In a browser the view doesn't go full screen and the window isn't resized:
the canvas fills the page. `tests/test_web_args.gd` checks both files headless. More in `docs/web-play.md`.

## The pieces

- `scripts/world_model.gd` rebuilds who is where from events alone. The engine moves villagers only in
  `activity`, `arrive` and (a player's walked step, walk-1) `moved` events, and positions mirror the engine's (space-1): a villager at a place stands on its slot there (`slot`, worldmap.slot's arithmetic), a walker where worldmap.position puts it, at a tick boundary (`position`) or at a time inside a tick (`pos_at`). `test_positions.gd` holds both to the engine. The lerp between boundaries in a recorded world is for drawing only.
- `scripts/live_client.gd` speaks protocol 3: in god scope hello, backlog, ticks, acks, `fire` and controls; in inhabitant scope (`--inhabit N`) its villager's view, witnessed events and `act`. The action menu is the server's `offer`, one button per action (and person it may name), never computed in GDScript.
- `scripts/inhabit_ui.gd` puts an inhabitant's stream into words: what happened (each witnessed event and each receipt as a sentence), its status, today's plan, who is here and what they were last seen doing, and a label for each button. After a press every button waits for the next tick, and buttons the engine can only refuse are left off: asks and theft need the person here, and "ask family" appears only for family who are here (seek, avoid and gifts work from anywhere; a gift walks there first). It reads what the server sent and decides nothing.
- `scripts/walk_keys.gd` (walk-1) holds the keys' arithmetic and nothing else: how far a held key moves the drawn body (the engine's `walk` tiles a tick at the world's pace, capped at 12 tiles a second), which drawn villager is in reach, and the E list, which is the server's `offer` for where the body stands with Talk first. In the panels (`--panels 1`; the clean view has no E list or number key), WASD or the arrows walk, E opens the list and 1 to 9 pick from it, T or Enter starts a line to the villager in reach, Esc leaves a box. The body is drawn ahead of the engine between ticks; the tile it reached is sent as a `walk` act at most once a second, on key release and before any other act, and the engine's `moved` answer is what counts.
- time-1b: every act but a line said is answered the moment it arrives, with its receipt and the body's new view in an `early` message, so `ctl_inhabitant.gd` frees the buttons as soon as that act's ack finds its receipt here, not at the next tick. An act costs the body one sim-minute; the runner lands one sent sooner when the body is free, and `inhabit_ui.gd` words the rare `busy` refusal. A line said still waits for its tick.
- reach-1: a walker in the view's `seen` is drawn along its `track` while the tick's clock is inside its `in`, so someone walking by shows only while in sight. E and T pick whoever is drawn nearest among those here, those within a tile (`reach`) and those the server offers to `hail`: T on a passer too far for a line sends `hail` (its name tag reads "T: call out"), they stop and wait, and once you stand beside them T talks and E lists what the offer names. `world_model.gd` reads `halt` and draws every walker one tick behind its route, as the engine's `Sim.pos`. Words from someone in sight but out of reach read "says something, too far off to hear".
- things-1: in a world started with `--things`, each thing in the view is drawn on its tile (`art.gd`, from shapes for now), one in reach with a ring. `inhabit_ui.gd` turns the offer's `take`, `use`, `drop` and `hand` into items with the kind's own labels (`Words.thing_items`), which the E list shows after whoever is in reach and the menu shows as a "Things" row; a thing is acted on at once, never queued in a plan. The status panel says what is in your hands. The words come from the engine's kinds table (`asiimov/things.py`) through `verb_words.gd`. `tests/test_things.gd` walks to the woods, picks a flower up from the E list, puts it down, and picks berries.
- deal-1: the server's `offer.offer` puts "offer a trade" on a villager's row and in the E list; pressing it opens the Trade panel on them instead of sending anything (`ctl_inhabitant.gd` `_choose`, `_refresh_trade`). `offer_box.gd` holds the panel's rules apart from its widgets: what each side can hold (your food, coin and the things in your hands; any count of their food and coin, and the things the view shows in theirs), the two sides the act carries, and a side in the engine's own words. Offer sends `{action: "offer", target, give, want}`; an offer is never queued in a plan. `inhabit_ui.gd` words the `offered` event, the offer's `deal` (a trade, a gift, an ask that was given, or a yes with nothing changing hands and why) and a refused offer's reason from `verb_words.gd`; under a villager's no the feed adds "No trade: nothing changed hands." `--trade 1` opens the panel on the first villager in reach (for screenshots). `tests/test_offer.gd` checks the rules and the lines, then gives a gift, makes an offer and reads its answer and deal, and gets an impossible offer refused.
- verbs-1: the words for each verb and each reason (`Words.ACTION`, `SHORT`, `DOING`, `ASKING`, `ASKED`, `VERB`, `NOW`, `WHY`, `TO_YOU`, `BY_THEM`, `HERE_ONLY`, `RATED`) live in `scripts/verb_words.gd`, which `python -m asiimov.verbs` writes from the engine's verb table (`asiimov/verbs.py`). Don't edit that file: change the table and run the command; `tests/test_verbs.py` fails when the two differ.
- time-1a (protocol 3): a walk is answered the moment it arrives, between ticks too, with an `early` message carrying its `moved` event and the body's new view, which `live_client.gd` takes as the view. The engine bounds a walk by walking speed over sim-time, so the body on screen and the engine's tile stay together while a key is held.
- `tests/test_walk.gd` (walk-1): the keys' arithmetic, a walked body in the world model, and a live walk out into the open and into the market, with a step and an act in one tick. Needs a paused live world stepped to a waking hour (`python scripts/s16b.py op URL "" step --until 60`).
- `tests/test_inhabit.gd` (bar 6): inhabits a villager while a god client steps the world, presses menu buttons and checks every applied act's receipt arrives in its own stream.
- `scripts/main.gd` is the window: the launch's arguments, the scale, the bar along the bottom (play/pause, the timeline's
  scrubber, the clock) and each frame. The launch picks one controller (`scripts/ctl.gd` is what main asks of it):
  `ctl_playback.gd` for a log or a pack, `ctl_inhabitant.gd` with `--inhabit` (the clean view; with `--panels 1`
  the feed, the plan, Talk, Trade, the keys), else `ctl_god.gd` (the whole village, and fire). `scripts/map_view.gd` draws the map under the panels from
  the controller's state. (One file, `main.gd`, until the split of 2026-12-03; the functions moved whole.)

## Tests (headless, also in CI: `.github/workflows/godot.yml`, the pinned binary, SHA-512 checked)

    python client/godot/tests/make_fixture.py /tmp/fx --agents 100 --days 3 --seed 4
    godot --headless --path client/godot --script res://tests/test_positions.gd -- /tmp/fx
    python -m asiimov.live --out /tmp/live --paused &   # then:
    godot --headless --path client/godot --script res://tests/test_live.gd -- ws://127.0.0.1:8765/ 300

`test_positions.gd` checks every villager at every tick boundary against `Sim._pos`, read from the live sim
by `make_fixture.py`, never against the viewer. `test_live.gd` steps a paused live world and checks each
tick's rebuilt positions against the engine's `pos` in that tick's view, and that one `fire` is acked as
applied with its event's id.

`test_playback.gd` (G7's bar) checks a playback pack, as the client reads it, against the engine's replay at
every 10th view tick: positions, holdings and who is at each place.

## Playback packs and exports (G7)

A log alone doesn't carry what villagers hold. `tools/make_playback.py LOG OUT.json.gz` replays the log on the
engine, every event checked against the record, and writes a pack: the events without their mind records, plus
each villager's food and coin after every tick where they changed. The client reads the rows and works out
nothing. A log replays only on the engine that wrote it, so an older log needs `--engine DIR`, a checkout of
that engine (`git worktree add DIR COMMIT`). A live run's log, which has no end event, replays as far as it goes.

`export_presets.cfg` has four presets: Web (no threads, so any static host serves it with no special headers),
Linux, Windows and macOS (universal, ad-hoc signed: a downloaded copy needs right-click, Open). An export that
finds `res://bundled/playback.json.gz` plays it when started with no `--url` or `--log`; the folder is not in
git, CI fills it before it exports. With the 4.3 export templates installed:

    python client/godot/tools/make_playback.py runs/demo client/godot/bundled/playback.json.gz
    mkdir -p build/web && godot --headless --path client/godot --export-release Web
    node client/godot/tests/web_smoke.js build/web shot.png   # serves build/web, opens it in headless Chromium

CI (`godot.yml`, job `export`) does this from a clean checkout on every push to main and every PR, runs the
Linux build and the web build with no engine behind them, and uploads all four builds as one artifact.
