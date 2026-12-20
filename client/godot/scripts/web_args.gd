# A web build's launch arguments, read from the page's address: ?inhabit=3&panels=1 as --inhabit 3 --panels 1, and
# ?brief=0 as --brief 0 (the arrival beat off, session_arc.beat_enabled). ?words-only= is no longer read: the clean
# view is words only (2026-12-19).
# Only the keys in KEYS are read; a url, a token, a log or a screenshot path never comes from a link (preventing a
# crafted link from pointing a gateway-hosted build at another server). With no query the arguments are the command
# line's, unchanged (desktop, and web_smoke.js on a bare /). A live launch joins the page's own host at /ws (wss on
# https). Pure functions, so tests/test_web_args.gd runs headless; the browser is reached only through
# Engine.get_singleton, so a desktop or CI parse never depends on it.
extends RefCounted

const KEYS := ["live", "inhabit", "panels", "ui-scale", "brief", "sfx", "intro"]  # never "url", "token", "log", "screenshot"


static func location() -> Dictionary:
	## The page's search, protocol and host, or {} off the web.
	if not (OS.has_feature("web") and Engine.has_singleton("JavaScriptBridge")):
		return {}
	var raw = Engine.get_singleton("JavaScriptBridge").call("eval",
			"JSON.stringify({s:location.search,p:location.protocol,h:location.host})", true)
	var d = JSON.parse_string(str(raw))
	if not d is Dictionary:
		return {}
	return {"search": str(d.get("s", "")), "protocol": str(d.get("p", "")), "host": str(d.get("h", ""))}


static func parse_query(search: String) -> Dictionary:
	var out := {}
	var q := search.trim_prefix("?")
	for item in q.split("&", false):
		var eq := item.find("=")
		var k := item if eq < 0 else item.substr(0, eq)
		var v := "1" if eq < 0 else item.substr(eq + 1)
		k = k.replace("+", " ").uri_decode()
		v = v.replace("+", " ").uri_decode()
		if k == "" or not k in KEYS or out.has(k):
			continue
		out[k] = v
	return out


static func ws_url(protocol: String, host: String) -> String:
	if host == "":
		return ""
	if protocol == "https:":
		return "wss://" + host + "/ws"
	if protocol == "http:":
		return "ws://" + host + "/ws"
	return ""


static func merge(cmd: Dictionary, query: Dictionary, protocol: String, host: String) -> Dictionary:
	## The command line wins; the query only fills what it left out. Returns {"web-error": words} when the link
	## can't be played.
	var out := cmd.duplicate()
	if query.is_empty():
		return out
	for k in query:
		if not out.has(k):
			out[k] = query[k]
	if out.has("inhabit") and not _whole_number(str(out["inhabit"])):
		return {"web-error": "That villager number isn't valid."}
	if out.has("url") and not (str(out["url"]).begins_with("ws://") or str(out["url"]).begins_with("wss://")):
		return {"web-error": "That village address isn't valid."}
	if (out.has("live") or out.has("inhabit")) and not out.has("url"):
		var u := ws_url(protocol, host)
		if u == "":
			return {"web-error": "Open this page over http(s) to join a live village."}
		out["url"] = u
	return out


static func _whole_number(s: String) -> bool:
	## Digits only: no sign, no point, not empty.
	if s == "" or not s.is_valid_int():
		return false
	for c in s:
		if c < "0" or c > "9":
			return false
	return s.to_int() >= 0
