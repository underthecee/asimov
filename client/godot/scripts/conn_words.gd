# Why the live connection ended, in a player's words. live_client.gd's `failed` gives "closed CODE REASON" for a
# closed socket (the gateway or the server's close reason) or the reason alone; a reason we know is worded, else
# the bare close code, else the raw string. Pure, for tests/test_web_args.gd.
extends RefCounted

const REASONS := {
	"body_taken": "Someone else is playing in this village right now. It holds one player at a time.",
	"agent_locked": "This village is set to one villager. Open the start page to join as them.",
	"god_refused": "This page joins as a villager. Open the start page and pick one.",
	"invite_required": "You need an invite link to join.",
	"bad_token": "The gateway's key for this world is wrong. Tell the host.",
	"bad_agent": "No villager with that number here.",
	"upstream_down": "The village server isn't answering.",
	"busy": "Too many people are connected; try again shortly.",
	"engine_error": "The world stopped on an error. Tell the host.",
	"gateway_stopping": "The village gateway is shutting down.",
}
const CODES := {
	1000: "The world closed the connection.",
	1001: "The server went away.",
	1006: "Connection lost.",
	-1: "Connection lost.",
}


static func why(r: String) -> String:
	var code := -999
	var reason := r
	if r.begins_with("closed "):
		var rest := r.substr(7)
		var sp := rest.find(" ")
		var c := rest if sp < 0 else rest.substr(0, sp)
		reason = "" if sp < 0 else rest.substr(sp + 1)
		if c.is_valid_int():
			code = c.to_int()
	reason = reason.strip_edges()
	if REASONS.has(reason):
		return REASONS[reason]
	if CODES.has(code):
		return CODES[code]
	return "disconnected: " + r
