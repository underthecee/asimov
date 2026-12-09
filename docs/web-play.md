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

- The runner's upstream token is added by the gateway on its side; it is never sent to a browser. (Note: in
  `--launch` mode, `asiimov.live` only accepts `--token` on its command line, so the generated loopback token is
  visible to same-host local `ps`.)
- The `god` scope (the whole world's view) is refused by default (`god_refused`, close code 4000).
- With an invite, a browser needs the invite cookie; every websocket upgrade must come from the gateway's own
  origin (another `Origin` gets 403, and loopback binds reject DNS-rebinding `Host` headers). If you reach a
  loopback gateway through a port forward that changes the port (such as `ssh -L 9000:127.0.0.1:8080`), pass
  `--public-url http://localhost:9000`.
- One player per village at a time: a second tab gets `body_taken` and can press **R** to rejoin once the
  first player has left.
- A tab that stops answering pings is dropped within 60 s, and its villager is released.

## Automated checks

    godot --headless --path client/godot --script res://tests/test_web_args.gd   # the client's URL arguments
    python3 -m pytest -q tests/test_web_play.py tests/test_build_web.py          # gateway; build helper (offline)
    node client/godot/tests/web_live_smoke.js build/web-live [shot.png]          # the build, live, through the gateway
    node client/godot/tests/web_smoke.js build/web [shot.png]                    # the bundled (offline) build

The two Node checks need Playwright (`npm i playwright`, or `playwright-core` with `WEB_SMOKE_CHANNEL=chrome`
for an installed Chrome). `web_live_smoke.js` launches its own sandbox world, checks the Origin check, the god
refusal, joining from the start page, walking, `body_taken` and **R**, and a clean Ctrl-C; `PYTHON` picks the
interpreter. `web_smoke.js` needs a build with the bundled pack (CI's `build/web`), not `build/web-live`.
