# Headless, no server:  godot --headless --path client/godot --script res://tests/test_web_args.gd
# A web build's arguments from the page's address (web_args.gd) and why a live connection ended, in words
# (conn_words.gd): an empty query changes nothing, the command line wins, only the known keys are read, a live
# launch with no url joins the page's own host at /ws, and a bad link is refused in words.
extends SceneTree

const WebArgs := preload("res://scripts/web_args.gd")
const ConnWords := preload("res://scripts/conn_words.gd")

const BAD_NUMBER := "That villager number isn't valid."
const BAD_URL := "That village address isn't valid."
const NOT_HTTP := "Open this page over http(s) to join a live village."

var bad := []


func check(ok: bool, what: String) -> void:
	if not ok:
		bad.append(what)


func _init() -> void:
	# 1. An empty query leaves the command line exactly as it was.
	for cmd in [{}, {"log": "runs/demo/events.jsonl"}, {"url": "ws://127.0.0.1:8765/", "inhabit": "3"},
			{"inhabit": "x"}, {"live": "1"}]:
		for q in ["", "?", "?token=t&log=x&screenshot=s&nope=1"]:
			var got := WebArgs.merge(cmd, WebArgs.parse_query(q), "http:", "localhost:8080")
			check(got == cmd, "an empty query %s changed %s: %s" % [q, cmd, got])
	check(WebArgs.merge({}, {}, "file:", "") == {}, "nothing in, something out")
	check(WebArgs.location() == {}, "a location off the web")

	# 2. Only the known keys, and the first of a repeated one.
	var q := WebArgs.parse_query("?token=abc&url=wss://evil/ws&log=runs/x&screenshot=a.png&foo=1&inhabit=3&inhabit=5&panels&ui-scale=1.5")
	check(q == {"inhabit": "3", "panels": "1", "ui-scale": "1.5"}, "parse_query: " + str(q))
	check(WebArgs.parse_query("inhabit=4") == {"inhabit": "4"}, "a query without its ?")
	check(WebArgs.parse_query("?=3&&live") == {"live": "1"}, "an empty key or item")
	check(WebArgs.parse_query("?ui-scale=1+5%20x")["ui-scale"] == "1 5 x", "+ and %20 decoding: "
			+ str(WebArgs.parse_query("?ui-scale=1+5%20x")))
	check(WebArgs.parse_query("?ui%2Dscale=2") == {"ui-scale": "2"}, "an encoded key")
	check(WebArgs.parse_query("?ui-scale=1=2") == {"ui-scale": "1=2"}, "split on the first = only")

	# 3. The command line wins over the query.
	var m := WebArgs.merge({"inhabit": "7", "url": "ws://127.0.0.1:8765/"}, WebArgs.parse_query("?inhabit=3&url=wss://x/ws&panels=1"),
			"https:", "example.ts.net")
	check(m == {"inhabit": "7", "url": "ws://127.0.0.1:8765/", "panels": "1"}, "command line precedence: " + str(m))

	# 4. Same-origin /ws for a live launch (and query url= is ignored so links can't redirect to another server).
	m = WebArgs.merge({}, WebArgs.parse_query("?inhabit=3&url=wss://evil.example/ws"), "http:", "localhost:8080")
	check(m == {"inhabit": "3", "url": "ws://localhost:8080/ws"}, "http inhabit ignores query url: " + str(m))
	m = WebArgs.merge({}, WebArgs.parse_query("?inhabit=3"), "https:", "example.ts.net")
	check(m == {"inhabit": "3", "url": "wss://example.ts.net/ws"}, "https inhabit: " + str(m))
	m = WebArgs.merge({}, WebArgs.parse_query("?live=1"), "https:", "example.ts.net")
	check(m == {"live": "1", "url": "wss://example.ts.net/ws"}, "live: " + str(m))
	m = WebArgs.merge({}, WebArgs.parse_query("?panels=1"), "https:", "example.ts.net")
	check(m == {"panels": "1"}, "no live launch, no url: " + str(m))
	check(WebArgs.ws_url("http:", "") == "" and WebArgs.ws_url("file:", "x") == "" and WebArgs.ws_url("ws:", "x") == "",
			"ws_url off http(s)")
	m = WebArgs.merge({}, WebArgs.parse_query("?inhabit=3"), "file:", "")
	check(m == {"web-error": NOT_HTTP}, "file: " + str(m))
	m = WebArgs.merge({}, WebArgs.parse_query("?inhabit=3"), "http:", "")
	check(m == {"web-error": NOT_HTTP}, "no host: " + str(m))

	# 5. A command-line url, good and bad (query url= is dropped before merge).
	m = WebArgs.merge({"url": "wss://host/path"}, WebArgs.parse_query("?inhabit=2"), "http:", "localhost:8080")
	check(m == {"inhabit": "2", "url": "wss://host/path"}, "an explicit cmd url: " + str(m))
	m = WebArgs.merge({"url": "ftp://bad"}, WebArgs.parse_query("?inhabit=2"), "http:", "localhost:8080")
	check(m == {"web-error": BAD_URL}, "ftp url: " + str(m))
	m = WebArgs.merge({"url": "http://x/ws"}, WebArgs.parse_query("?inhabit=2"), "http:", "localhost:8080")
	check(m == {"web-error": BAD_URL}, "http url: " + str(m))

	# 6. A villager number that isn't one.
	for v in ["x", "-1", "1.5", "", "+3", " 3", "3a", "0x3", "1e2"]:
		m = WebArgs.merge({}, {"inhabit": v}, "http:", "localhost:8080")
		check(m == {"web-error": BAD_NUMBER}, "inhabit=%s: %s" % [v, m])
	m = WebArgs.merge({}, WebArgs.parse_query("?inhabit="), "http:", "localhost:8080")
	check(m == {"web-error": BAD_NUMBER}, "?inhabit=: " + str(m))
	m = WebArgs.merge({}, WebArgs.parse_query("?inhabit=0"), "http:", "localhost:8080")
	check(m.get("inhabit") == "0" and m.get("url") == "ws://localhost:8080/ws", "villager 0: " + str(m))

	# 7. Why it ended, in words.
	for k in ConnWords.REASONS:
		check(ConnWords.why(k) == ConnWords.REASONS[k], "bare " + k)
		check(ConnWords.why("closed 4000 " + k) == ConnWords.REASONS[k], "closed 4000 " + k)
		check(ConnWords.why("closed 1006 " + k + " ") == ConnWords.REASONS[k], "a reason wins over its code: " + k)
	check(ConnWords.why("closed 4000 body_taken").begins_with("Someone else is playing"), "body_taken")
	check(ConnWords.why("closed 4000 god_refused").begins_with("This page joins as a villager"), "god_refused")
	check(ConnWords.why("closed 1000 ") == "The world closed the connection.", "1000")
	check(ConnWords.why("closed 1001 ") == "The server went away.", "1001")
	check(ConnWords.why("closed 1006 ") == "Connection lost.", "1006")
	check(ConnWords.why("closed 1011 ") == "The server hit an error.", "1011")
	check(ConnWords.why("closed -1 ") == "Connection lost.", "-1")
	check(ConnWords.why("closed 1006") == "Connection lost.", "1006 with no space after")
	check(ConnWords.why("closed 4000 something new") == "disconnected: closed 4000 something new",
			"unknown: " + ConnWords.why("closed 4000 something new"))
	check(ConnWords.why("unknown protocol 2") == "disconnected: unknown protocol 2", "unknown, not closed")
	check(ConnWords.why("") == "disconnected: ", "empty")

	# 8. The arrival beat's switch and the opening vignette switch come from a link; words-only no longer does (the
	# clean view is words only, 2026-12-19), so a link that names it changes nothing.
	check(WebArgs.parse_query("?inhabit=3&brief=0") == {"inhabit": "3", "brief": "0"}, "brief=0: " + str(WebArgs.parse_query("?inhabit=3&brief=0")))
	check(not WebArgs.KEYS.has("words-only"), "words-only is still a link's key")
	check(WebArgs.parse_query("?inhabit=3&intro=0") == {"inhabit": "3", "intro": "0"}, "intro=0: " + str(WebArgs.parse_query("?inhabit=3&intro=0")))
	check(WebArgs.parse_query("?inhabit=3&intro=1") == {"inhabit": "3", "intro": "1"}, "intro=1: " + str(WebArgs.parse_query("?inhabit=3&intro=1")))

	for b in bad:
		printerr("web args: " + b)
	print("web args: %s" % ("ok" if bad.is_empty() else "%d failed" % bad.size()))
	quit(0 if bad.is_empty() else 1)
