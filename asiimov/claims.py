"""relay-1 (plan/relay-1-spec.md): claims, what a villager holds of what someone said or did.

A claim is a record in its holder's own state (a["claims"]), never a fact of the world: the log holds what
happened, and a claim only what this villager was told of it (R1). The two never merge, and in relay-1 a claim
moves nothing: no affinity, no belief. Only the minds read it (R4).

This module is the claims' words and nothing else: what a claim says at each hop, the cut its quote takes on the
way, and the lines a prompt shows. Sim makes, passes and delivers claims, each change inside an event.

A claim (ints and strings only):
  id      the event that gave it to this holder: the line, receipt or deal it saw, or the talk or `told` it heard in
  origin  the first cause event's id. A holder keeps one claim per origin: fewer hops, then the fresher (R9)
  by      whose line or act it is about
  to      the villager it was said or done to, who held it first
  k, x    its kind (a key of WORDS) and the kind's own detail ("1 food", "2 coin for a flower")
  quote   the words said, where there are any, cut for its hop; a cut quote ends with CUT
  about   the ids it is about: `by`, then the villagers its words name
  from    who told the holder (`by` itself at hop 0)
  tick    when the holder got it
  hops    0 as seen or heard first-hand; 1 as told by the one who was; 2 as told on from there
  what    the engine's sentence for it, as this holder has it (words(), below)
  relay   1 on a claim delivered for a held `tell`: carried on purpose, whole
"""

RELAY = {"step_ticks": 18, "quote": [120, 60, 30], "keep": 12, "a_day": 3}
"""The stake (stakes["relay"]), recorded in genesis. step_ticks: how long a tell's errand may take to reach its
target (a supply run's 18). quote: the most of the quoted words a claim keeps at hop 0, 1 and 2, cut at a word; a
claim on the last hop isn't passed on. keep: the most claims one villager holds (the oldest goes first, never one
held for an open tell). a_day: the most tells one villager takes on for one player in a day (R10, as offers)."""
CUT = "…"  # how a cut quote ends, so a mind reads it as partial (Steering 2026-12-03 03:58Z)
HEADING = "# What I've been told"
SHOWN_ANSWER, SHOWN_DAY = 3, 2  # R7: the most claims an answer's prompt shows, and a plan's or a reflection's

# The engine's sentence for each kind. {p}: who it is about. {w}, {W}, {wv}: the villager it was said or done to, as
# an object, at a sentence's start, and as a later subject: "me", "I", "I" to that villager itself; its name one hop
# on; "someone", "Someone", "they" after that (R3: detail is lost by rule, never invented). {x}: the kind's detail.
WORDS = {
    "said": "{p} said to {w}",
    "gave": "{p} gave {w} {x}",
    "offer_yes": "{p} offered {w} {x}, and {wv} said yes",
    "offer_no": "{p} offered {w} {x}, and {wv} said no",
    "offer_gone": "{p} offered {w} {x}, and left before {wv} answered",
    "want_yes": "{p} asked {w} for {x}, and {wv} gave it",
    "want_no": "{p} asked {w} for {x}, and {wv} said no",
    "want_gone": "{p} asked {w} for {x}, and left before {wv} answered",
    "stole": "{p} stole food from {w}",
    "rob_tried": "{p} tried to steal food from {w}",
    "asked_yes": "{p} asked {w} for food, and {wv} gave 1 food",
    "asked_no": "{p} asked {w} for food, and {wv} said no",
    "bought_yes": "{p} bought 1 food from {w} for {x} coin",
    "bought_no": "{p} offered {w} {x} coin for 1 food, and {wv} said no",
    "ask_met": "{W} asked {p} for food, and {p} gave 1 food",
    "ask_refused": "{W} asked {p} for food, and {p} said no",
    "buy_met": "{W} asked to buy food from {p}, and {p} sold 1 food",
    "buy_refused": "{W} asked to buy food from {p}, and {p} said no",
    "trade_met": "{W} came to {p} for {x}, and {p} sold it",
    "trade_refused": "{W} came to {p} for {x}, and {p} said no",
    # contract-1 (asiimov/contracts.py): a promise the world held, broken or kept. Written by the engine from the
    # `breach` or `kept` event, about any body: a villager's word is news as a player's is.
    "broke": "{p} promised {w} {x} and didn't hand it over",
    "kept": "{p} promised {w} {x} and handed it over",
    "late": "{p} promised {w} {x} and handed it over late",
}


def words(k: str, x: str, by: str, to: str, hops: int) -> str:
    """A claim's sentence at `hops`: `by` and `to` are names."""
    w, big, later = ("me", "I", "I") if hops == 0 else (to, to, to) if hops == 1 else ("someone", "Someone", "they")
    return WORDS[k].format(p=by, w=w, W=big, wv=later, x=x)


def cut(quote: str, n: int) -> str:
    """The quote kept to `n` characters, cut at a word and ending with CUT if anything went. One already cut that
    fits stays as it is."""
    body = quote[:-len(CUT)] if quote.endswith(CUT) else quote
    if len(body) <= n:
        return quote
    head = body[:n + 1]
    at = head.rfind(" ")
    return (head[:at] if at > 0 else body[:n]).rstrip(" ,;:.!?-") + CUT


def said(c: dict) -> str:
    """The claim as one sentence, with its quoted words where it has any."""
    return c["what"] + (f': "{c["quote"]}"' if c["quote"] else "")


def line(c: dict, names: dict, ticks_per_day: int, stranger: bool = False) -> str:
    """One line of a prompt's "What I've been told": the day the holder got it, who told it, and the claim.
    `stranger`: the holder has never met the one it is about, and the line says so."""
    day = f"Day {c['tick'] // ticks_per_day}"
    if c["hops"] == 0:
        return f"- {day}: {said(c)}"
    about = f" about {names[c['by']]}, whom I've never met" if stranger else ""
    asked = f", as {names[c['by']]} asked" if c.get("relay") else ""
    return f"- {day}: {names[c['from']]} told me{about}{asked}: {said(c)}"
