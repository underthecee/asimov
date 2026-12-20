# Playing a live world in the browser

The web build of the Godot client, served by the gateway (`scripts/web_play.py`), plays a live world in any
recent browser: a start page lists the villagers, **Enter Village** puts you in one, and the gateway relays
your session to the live runner (`asiimov.live`). The gateway holds the runner's token, so the browser never
sees it.

## Quick start (local sandbox)

    python3 scripts/build_web.py --install-template   # first time: downloads the pinned templates (1 GB, SHA-512 checked)
    python3 scripts/build_web.py                      # later builds
    python3 scripts/web_play.py --launch --out runs/web-play --agents 100 --seed 17 --sandbox

Then open the URL it prints (http://127.0.0.1:8080/ by default), pick a villager and press **Enter Village**.
Ctrl-C stops the gateway and the world it launched.

`build_web.py` reads the Godot version and the templates' URL and SHA-512 from `.github/workflows/godot.yml`,
so it builds exactly what CI builds. It finds Godot from `--godot PATH`, `$GODOT`, the macOS app bundle or
`godot` on PATH, and refuses a different version unless `--any-version`. It installs only the web template
(`version.txt` and `web_nothreads_release.zip`) and deletes the archive afterwards unless `--keep-archive`; an
interrupted download resumes on the next run. Output goes to `build/web-live/` (`--out` to change), with a
`.asiimov-build.json` naming the commit it was built from. If Godot rewrites `client/godot/export_presets.cfg`
during the export, the script puts the original bytes back and says so.

## The world players arrive in

**Warm start.** With `--launch`, the gateway starts the world paused and brings it to `--start-tick` before it
serves the page (default `48`, Day 1 08:00, when the village is awake; `0` serves it from tick 0, asleep). A new
world (no `events.jsonl` in `--out`) is stepped by `asiimov.live` itself to tick N-1 (its own `--start-tick`, before
it listens), then the gateway takes the last step over the socket, which hands the status page a view to start from.
A reopened world, or one with `--mind llm`, is stepped over the socket one tick at a time. A reopened world (the same
`--out`) already at or past that tick is never re-stepped: it carries on where it stopped. A new world gets
`--live-wait + --warm-wait` seconds to come up, since it steps before it listens; if that runs out, the same command
continues it. `--warm-wait S` (default 600) caps the warm-up's wall time; past it the gateway says so and serves
the world wherever it got to. `--start-tick` is for `--launch` only: a world the gateway didn't start isn't its to
step. With `--mind llm` the warm-up calls the model for every waking villager (and warns past tick `144`), so keep it
short.

**Ready-to-play villagers.** The start page (`/`) shows up to four spotlight cards (hidden when `--agent` pins a
single villager): villagers with the most at stake right now, each with a portrait, a first name and one line said to
whoever would step in ("Kaluan Vota owes you 6 coin by noon today.", "You owe Kasavo Vota 6 coin by noon today.").
Under the row, the chosen villager's whole reading: name and role, where you'd stand and with whom, then what is at
stake. Every word is the gateway's `Observer.situation` (`hook` and `you` in `/api/status`), read off the engine's
own events (promises open, words broken, fires, deals, talk) and the view, never a client's guess, a mind's words
or a narrator's. It says what is true now: what is owed after partial payments, a meeting at its place and hour,
"alone" only with nobody else there (with only sleepers, "the only one awake"), and "talking with" only while the
other is still beside them awake ("spoke with ... a moment ago" once they have parted). **or anyone** opens the full
list.

**Arriving.** On entering a villager in the browser, the opening vignette comes up over the clean view once the
welcome's event backlog is in: the village day, who you are (portrait, name, trade, the hour and where you stand), what
your trade is, the one stake pressing on you right now, how to play in three beats (Move & Click · Speak Freely · Keep
Your Word) and a **Step into Aorangi** button. Enter, Space, Esc or the button puts it away. It never opens over the
menu, the recap, the journal or the map; it waits for them to close. It is on by default in the browser (`?intro=0` in
the URL turns it off) and off on the desktop unless `--intro 1`. Without it, the game's title and premise rise at the
top of the screen for a few seconds instead (`?brief=0` turns that off too). The protocol has no "backlog complete"
marker, so nothing waits for one: each chunk of the backlog, however late it comes (a paused world sends no tick to
carry it), is taken in as it lands, and the promises in the journal and on the conversation's strip follow it. Nothing
pops up over the world as it lands. There is no arrival card, objectives deck or story line (2026-12-19). Neither the
vignette nor the title shows in a `--screenshot`, `--panels`, `--say` or `--trade` launch.

**Playing: one grammar, as in Stardew Valley (2026-12-20).** Past the vignette, the clean view has no panels, buttons,
lists, E menu or number keys (`client/godot/README.md` has the whole of it). The start page's **Controls** drawer, the
in-game menu (Esc) and the keys' plate at the foot of the screen all say the same:

| Keys | Does |
| --- | --- |
| **WASD** / **Click** | move |
| **Click** / **Space** | act & talk: a villager, a field, a tree, a thing, a stall, the notice board or your bed |
| **Enter** | talk |
| **M** | map |
| **J** | journal |
| **Esc** | close / menu |

- **Click a villager** to talk, or press **Space** beside one. Their conversation opens at the foot of the screen and
  a click walks you up to them. Its line has the keys at once, so type freely: **Enter** sends it, and **Esc** closes
  the conversation and stops the walk up. While you type, the line's end says so ("Enter to send · Esc to close").
  Someone walking by is called to and stops while you walk up.
- **Click a field plot or a tree** to walk up and work it, or press **Space** at one in reach. **Click a thing** (a
  flower or a berry bush in the woods, your bench at work, the stall at the market, your bed), or press **Space**
  beside it, to pick it up or use it, as the world offers; your bed at home by night rests you until morning. **Click
  the goods stall** to trade, and **the notice board** at the plaza to read it (**Space** opens either where you stand
  by it). Their pages work like a Stardew shop: click to buy, sell or give, and **Esc** or a click anywhere off the
  page puts it away. The pill by the pointer always says what a click does, from afar too ("Click to cut wood",
  "Click to walk & talk · Ari"). A give, a trade or a deal with a villager is said, never clicked.
- **Space** acts on the one best thing in reach, in this order: work you can do here, a thing beside you, the goods
  stall's or the notice board's page, else whoever nearest can hear you. With nothing in reach it does nothing.
- **Enter** talks to whoever is nearest. **WASD** walks (the arrows too), and so does a click on the ground. **M** opens
  the village map, **J** the journal, and **Esc** puts away whatever is open, else opens the menu. **R** rejoins after
  the connection ends, and the wheel zooms.

## Attaching to a world that is already running

Point the gateway at the runner instead of `--launch`:

    python3 scripts/web_play.py --upstream ws://127.0.0.1:8765/ --build build/web-live
    python3 scripts/web_play.py --upstream wss://POD-8765.proxy.runpod.net/ \
        --upstream-token-file runs/pods/POD.token --build build/web-live

The token file stays on the gateway's machine; the gateway adds it to its upstream connection itself.

## Sharing with playtesters

Every player joins as a villager, and a join or leave is an event in the world's log (`possess`, `release`).
**Always give a playtest its own `--out` directory** (e.g. `runs/playtest-2026-12-08`) so those events never
land in a reference run.

1. **Tailscale Funnel** (simplest from a Mac, HTTPS for free):

       python3 scripts/web_play.py --launch --out runs/playtest-X --agents 100 --seed 17 --sandbox \
           --invite auto --public-url https://MAC.TAILNET.ts.net
       tailscale funnel --bg 8080
       # ... playtest ...
       tailscale funnel reset

   `--invite auto` prints an invite link; only browsers that opened it get the invite cookie. For players on
   your tailnet only, use `tailscale serve --bg 8080` instead of `funnel`.

2. **The gateway on a RunPod pod**, next to the world: start the pod with the gateway's port exposed over
   HTTP (`python scripts/runpod_pod.py up ... --port 8080`), copy `build/web-live/` to it, and run `web_play.py`
   there with `--host 0.0.0.0 --invite auto --public-url https://POD-8080.proxy.runpod.net`. Players open the
   printed invite link. Never expose one port as both http and tcp (L42: neither route answered); a tcp fallback
   gets its own port.

3. **Cloudflare Quick Tunnel** (no account):

       cloudflared tunnel --url http://127.0.0.1:8080

   It prints a `https://*.trycloudflare.com` URL; pass it as `--public-url`. The proxy drops idle connections
   after about 100 s; the gateway's 20 s pings keep a playing tab's socket open.

4. **LAN**: `--host 0.0.0.0 --invite auto`, and players open `http://YOUR-IP:8080/`. Plain http works: the
   build is the no-threads web export, which needs no cross-origin isolation.

## What the gateway enforces

- The runner's upstream token is added by the gateway on its side; it is never sent to a browser. `--launch`
  passes the token it generates to `asiimov.live` as `ASIIMOV_LIVE_TOKEN` in the child's environment, never on its
  command line, so it does not show in `ps`.
- The `god` scope (the whole world's view) is refused by default (`god_refused`, close code 4000).
- With an invite, a browser needs the invite cookie; every websocket upgrade must come from the gateway's own
  origin (another `Origin` gets 403, and loopback binds reject DNS-rebinding `Host` headers). If you reach a
  loopback gateway through a port forward that changes the port (such as `ssh -L 9000:127.0.0.1:8080`), pass
  `--public-url http://localhost:9000`.
- One player per village at a time: a second tab gets `body_taken` and can press **R** to rejoin once the
  first player has left.
- A tab that stops answering pings is dropped within 60 s, and its villager is released.

## After a playtest: the digest

    python3 scripts/playtest_digest.py runs/playtest-X --out runs/digests/playtest-X.md --pack runs/digests/playtest-X.json.gz

The digest reads the run directory and writes one page: each session (the villager, from its `possess` to its
`release`, in world time and wall time), timing (act received to applied, tick wall time, and the click on a line
said to the villager's reply, p50/p95), the moments of each session in order (acts, with walks collapsed, lines said
and heard, asks, offers, deals, promises made, kept, broken and mended, fires, meetings), the could-nots that may
have broken immersion (acts the world refused with the engine's reason, intents the runner refused, engine errors,
and the narrator's dropped and fallback lines, marked as narration, not world), and the commands that turn the run
into a playback clip for the desktop client or the web build.

It only reads the run directory (`events.jsonl` or `events.jsonl.gz`, and `runner.jsonl`, `run.json` and
`narration.jsonl` when present) and skips a torn last line, so it is safe on a world that is still running. It
refuses an `--out` or `--pack` inside the run directory (exit 2). Without `--out` it prints to stdout; `--json`
prints the same data as JSON, and `--agent ID` keeps one villager's sessions. `--pack` also runs
`client/godot/tools/make_playback.py`; if that fails, the digest is still written and the exit code is 3. A breach's
private reckoning (why, what was paid, the cost, the mend) never appears in a digest.

With `--launch`, `--digest [FILE.md]` writes the digest when the gateway stops (bare `--digest`: `OUT.digest.md`
beside `--out`) and logs one line, `digest: FILE.md (N sessions, M moments, K could-nots)`. A path inside `--out`
is refused (exit 2). A digest that fails is logged with the command to run by hand; it never changes the exit code.

## A static demo anyone can open

    python3 scripts/build_web.py --bundle runs/demo [--out build/web-demo]
    node client/godot/tests/web_smoke.js build/web-demo shot.png

`--bundle` packs a finished run into the web build as its playback: the full log minus mind records (typed lines
included). The build needs no server beyond static files. Its `.asiimov-build.json` names only the run folder's
basename and hashes, never an absolute path.

## Automated checks

    godot --headless --path client/godot --script res://tests/test_web_args.gd   # the client's URL arguments
    godot --headless --path client/godot --script res://tests/test_intro_vignette.gd   # the opening vignette
    godot --headless --path client/godot --script res://tests/test_arrival_backlog.gd -- --url ws://127.0.0.1:9/ --inhabit 0
                                                                 # ... the backlog's chunks land, nothing pops up, H no key, one listener
    godot --headless --path client/godot --script res://tests/test_main_probe.gd -- --url ws://127.0.0.1:9/ --inhabit 0 --intro 1
                                                                 # ... the first minute by click: talk, things, the stall, work, Esc mid-walk
    godot --headless --path client/godot --script res://tests/test_convo.gd      # the conversation: its line, its way out while typing
    python3 -m pytest -q tests/test_web_play.py tests/test_build_web.py          # gateway; build helper (offline)
    python3 -m pytest -q tests/test_playtest_digest.py                           # the digest (read-only, no asiimov import)
    node client/godot/tests/web_live_smoke.js build/web-live [shot.png]          # the build, live, through the gateway
    node client/godot/tests/web_smoke.js build/web [shot.png]                    # the bundled (offline) build

The two Node checks need Playwright (`npm i playwright`, or `playwright-core` with `WEB_SMOKE_CHANNEL=chrome`
for an installed Chrome). `web_live_smoke.js` launches its own sandbox world, checks the Origin check, the god
refusal, joining from the start page, walking, `body_taken` and **R**, and a clean Ctrl-C; `PYTHON` picks the
interpreter. `web_smoke.js` needs a build with the bundled pack (CI's `build/web`), not `build/web-live`.
