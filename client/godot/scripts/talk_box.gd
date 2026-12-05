# The Talk box's rules, apart from its widgets (ctl_inhabitant.gd builds them): whom the line in the box goes to, and what
# becomes of a line that can't be said. It reads what it is given and decides nothing about the world.
# aipt3 (2026-11-20, Steering 09:07Z): 5 typed lines went to a villager the player hadn't meant (the list was
# rebuilt under the click, and a pick who had left was replaced by the first name on it), and about 8 lines were
# never sent, with nothing saying so.
extends RefCounted

var chosen := -1     # whom the line in the box is for
var picked := false  # the player picked them. The client replaces only its own default, never a pick.
# 67's AI playtest (C1): twice a line that opened with one villager's name ("Lulu, would you…") went to another,
# picked by a click on the wrong row of the list. Such a line waits: Say again within WARN_MS sends it as it is.
const WARN_MS := 6000
var warned := {}     # {"text", "to", "at"}: the line held back last, whom it would have gone to, and when

# A line addressed to someone: their name opening it (after an optional greeting) and followed by a comma, "!" or
# ":", or closing it after a comma. A name inside the line ("Tell Lulu to come find me") addresses nobody.
const NAME_RE := "([A-Z][A-Za-z'-]*(?: [A-Z][A-Za-z'-]*)?)"
const OPENS := "^\\s*(?:(?:hey|hi|hello|oh|well|listen|excuse me|good (?:morning|afternoon|evening|day))[\\s,!]+)?" \
		+ NAME_RE + "\\s*[,!:]"
const CLOSES := ",\\s*" + NAME_RE + "\\s*[?.!]*\\s*$"


func pick(id: int) -> void:
	chosen = id
	picked = true


func settle(ids: Array, has_text: bool) -> int:
	## Whom Say would send to now, or -1 for nobody. `ids`: who is here and can hear, in the list's order. The
	## first of them stands in only while the player has picked nobody and the box is empty: a line being written
	## keeps whom it was written to, and so does a pick, even after they've left.
	if not ids.has(chosen) and not picked and not has_text:
		chosen = int(ids[0]) if not ids.is_empty() else -1
	return chosen if ids.has(chosen) else -1


func note(ids: Array, has_text: bool, names: Dictionary, roles: Dictionary) -> String:
	## The line over the Talk row: whom Say sends to, or why it can't send and that the typed line is kept.
	if ids.has(chosen):
		return "To %s." % who(chosen, names, roles)
	var kept := " Your line is kept: pick who hears it." if not ids.is_empty() else " Your line is kept."
	if chosen >= 0:
		var gone := "%s isn't here now." % str(names.get(chosen, "They"))
		if has_text:
			return gone + kept
		return gone + (" Pick who to talk to." if not ids.is_empty() else "")
	if has_text:
		return ("Nobody is picked." if not ids.is_empty() else "Nobody is here to hear you.") + kept
	return ""


func unsent(ids: Array, names: Dictionary, roles: Dictionary, busy: bool) -> String:
	## Why Say sent nothing, for the log: a line that isn't sent is said to be unsent, and stays in the box.
	if ids.has(chosen):
		return "Not said yet: your last action is still on its way. Your line is kept: press Say again." if busy else ""
	return "Not said. " + note(ids, true, names, roles)


static func addressed(text: String, names: Dictionary, me := -1) -> Array:
	## The known villagers a line speaks to by name, as a vocative at its start or end (OPENS, CLOSES): every id
	## whose full name, or first name, is the name there. [] for a line that addresses nobody by name.
	var out := []
	for pat in [OPENS, CLOSES]:
		var re := RegEx.create_from_string("(?i)" + pat)
		var m := re.search(text)
		if m == null:
			continue
		var said := m.get_string(1).to_lower()
		var first := said.split(" ")[0]
		for id in names:
			if int(id) == me:
				continue
			var full := str(names[id]).to_lower()
			var own := full.split(" ")[0]
			if (said == full or said == own or first == own and said.split(" ").size() == 1) and not out.has(int(id)):
				out.append(int(id))
	return out


func hold_back(text: String, to: int, names: Dictionary, now_ms: int, me := -1) -> String:
	## Before Say sends `text` to `to`: "" to send it, or the line for the log when it waits. A line addressed by
	## name to someone, where `to` isn't one of those it names, waits once; Say again with the same line to the same
	## listener within WARN_MS sends it as it is.
	var named := addressed(text, names, me)
	if named.is_empty() or named.has(to):
		warned = {}
		return ""
	if str(warned.get("text", "")) == text and int(warned.get("to", -2)) == to and now_ms - int(warned.get("at", 0)) <= WARN_MS:
		warned = {}
		return ""
	warned = {"text": text, "to": to, "at": now_ms}
	return "Not said yet: your line speaks to %s but would go to %s. Pick %s from the list, or press Say again to send it to %s." \
			% [str(names.get(named[0], "them")), str(names.get(to, "them")), str(names.get(named[0], "them")),
			str(names.get(to, "them"))]


static func who(id: int, names: Dictionary, roles: Dictionary) -> String:
	var role := str(roles.get(id, ""))
	return str(names.get(id, "#%d" % id)) + (", " + role if role != "" else "")


static func lost(box_text: String, line: String, name: String) -> Dictionary:
	## A line that was sent and not heard (they had left, or were asleep, or the server refused it). `box`: what
	## the Talk box should hold now; `returned`: whether that is the lost line, to be selected whole so typing
	## replaces it; `log`: what the log says. With a newer line in the box the lost one is written out in the log.
	if box_text.strip_edges() == "":
		return {"box": line, "returned": true,
				"log": "Your line to %s is back in the Talk box: Say sends it again, typing replaces it." % name}
	return {"box": box_text, "returned": false,
			"log": "Your line to %s wasn't heard. The Talk box holds a newer line, so the lost one is kept here: “%s”"
			% [name, line.replace("[", "[lb]")]}
