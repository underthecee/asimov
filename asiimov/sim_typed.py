"""typed-acts (engine 100; joon 2026-12-10 13:48Z: "remove the trade / buttons within interactions, everything purely
through words / dialogue as we said, if feasible"; joon's card 14:20Z "Test typed gives and yes/no"): two of the acts
the conversation buttons send are read from the player's own typed line.

Two keys of the talk stake, each off by default and each only in a world with `typed`:

  answers  A typed yes or no to an ask a villager has standing with the player's body. The reading (`yesno`) is asked
           only on a line that asker hears while its ask stands. A yes is the player's `agree`, a no its `decline`,
           sent exactly as the chip sends it and citing the reading's event; anything else leaves the ask standing.
  hands    A typed gift of the body's own food or coin, made as the line is said. The reading (`hands`) is asked on
           every other typed line a villager hears (never on one said to a villager whose ask stands: that line is an
           answer, by the chip or by `answers`). A "gives now" of food or coin hands over the count the line says
           ("all": what the body holds); a count it cannot cover is refused with the give's own reason and nothing
           moves. A line read as paying something back (`owed` yes) moves nothing: pay-back by words did not pass its
           read, and the player's `settle` stays an act of its own. One rule of the ledger (Steering 2026-12-10
           14:52Z): a typed give, to someone the body owes, of exactly the good and count `settle` would hand over is
           that settle, citing the reading's event; anything else is a gift.

One gift is never two (Steering 2026-12-10 15:24Z, 15:50Z, 16:00Z): a player who taps a chip that hands a villager
food or coin (a yes to its ask, Give food, Give coin, Make good) and then types "sure, have some bread" is speaking
that gift, not giving twice; and so is one who typed the yes. So while that act is the player's last toward that
villager, the player has said them no line since, and the hour an ask itself waits (ASK_WAIT_TICKS) has not passed
(`tapped`, the goods it handed them and until when, kept on the player's record in a `hands` world), a typed gift of
one of those goods to them moves nothing more; the reading's event says so (`tapped`). A typed gift leaves no mark:
the same gift said twice is two gifts.

Both readings are of the player's words, not the villager's to decide (L49), so they are asked apart from any
villager: no soul, no memory, temperature 0, one call, in the commit round of the tick the line lands in, with the
line's private decision. The listener's answer is built a tick later from the world as the act left it, so its
prompt holds no new sentence: what moved is in its own notes. Words propose, the ledger moves state.

The prompts are the ones the blind reads passed, byte for byte (research/typed-acts/registration.md:
`answers` read 1, typed_acts.py sha256 d011a4d6; `hands` read 2, typed_acts2.py sha256 728c850c;
results/raw/typed-acts/read-1.md and read-2.md). tests/test_typed_acts.py pins their hashes.
"""
import json

from .memory import prompt_hash, tokens
from .minds import MindRequest
from .sim_base import ASK_WAIT_TICKS

YESNO_ATTEMPT, HANDS_ATTEMPT = 10, 11  # the readings' mind events, found by the listener, the tick and these
YESNO_VALUES = ("yes", "no", "neither")
YESNO_HEAD = 'Reply with JSON only: {"answer":"' + "|".join(YESNO_VALUES) + '"}'
# what a villager's ask of the player's body asked, by the ask's action (Talk._hold_ask), in the read's own words
YESNO_ASKS = {"ask_food": "for some of {who}'s food",
              "buy_from": "to sell them some food for {price} coin",
              "ask_kin": "for some food, as family",
              "trade": "to sell them some of what {who} makes"}


def yesno_prompt(who: str, to: str, ask: str, line: str) -> str:
    """who: the player's body. to: the villager whose ask stands. ask: what it asked, in words."""
    return (f'{YESNO_HEAD}\n\n{to} asked {who} {ask}.\n{who} then said to {to}: "{line}"\n\n'
            f"Does {who}'s line answer what {to} asked? yes: {who} agrees and lets {to} have it now, in any words,"
            f" gladly or grudgingly. no: {who} refuses or says they cannot, in any words, kindly or not. neither: the"
            f" line does not settle it: it asks something back, sets a condition or a price that was not asked, puts"
            f" it off until later, or talks of something else.")


HANDS_ACTS = ("gives now", "asks for", "offers", "promises later", "trades", "tells", "other")
HANDS_OWED = ("no", "yes")
HANDS_VALUES = ("food", "coin", "unnamed", "nothing")
HANDS_COUNT = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "all")
HANDS_HEAD = ('Reply with JSON only: {"act":"' + "|".join(HANDS_ACTS) + '","owed":"' + "|".join(HANDS_OWED)
              + '","hands":"' + "|".join(HANDS_VALUES) + '","count":"' + "|".join(HANDS_COUNT) + '"}')
GIVES = {"food": "give_food", "coin": "give_coin"}  # the act a read hand-over is, by its good
READ_EVENTS = ("mind_yesno", "mind_hands")  # the readings' mind events; a receipt whose first parent is one was sent by it


def hands_prompt(who: str, to: str, line: str) -> str:
    """who: the player's body. to: the villager it speaks to. The engine acts on `gives now` alone."""
    return (f'{HANDS_HEAD}\n\n{who} said to {to}: "{line}"\n\n'
            f"What is {who} doing with this line? act is one of:\n"
            f"gives now: {who} puts something of their own into {to}'s hands as they speak: a gift, help, thanks,"
            f" pay for something {to} already did, or a thing owed or promised before and handed over now. It can"
            f" be said shortly, as an order to take it: \"here, take it\", \"have two apples\", \"have a coin\","
            f" \"three coin for mending my roof\".\n"
            f"asks for: {who} wants {to} to give {who} something.\n"
            f"offers: {who} asks whether {to} wants something; nothing is handed over yet.\n"
            f"promises later: {who} says they will give it at a later time; nothing is handed over now.\n"
            f"trades: {who} names something they want back for it that {to} has not yet given or done, a price, or"
            f" a condition.\n"
            f"tells: the line tells of a gift, sale or payment that already happened (\"I already gave you\", \"she"
            f" bought\", \"he paid me\"), or one to or from someone else.\n"
            f"other: anything else, also plain talk about food, coin or prices, and a refusal.\n"
            f"owed is yes when the line says that what {who} hands over pays back a debt, a loan or a promise to"
            f" {to} (\"what I owe you\", \"as promised\", \"now we're even\"); else no. Thanks or pay for something"
            f" {to} did or gave is not a debt: no.\n"
            f"hands is what passes from {who} to {to} when act is gives now: food for anything to eat or drink, coin"
            f" for money, unnamed when the line names neither. For every other act hands is nothing. count is how"
            f" many {who} hands over: the number the line says, 1 when it says no number, all when it says all of"
            f" it; 1 when hands is nothing.")


# living-4 (Steering 2026-12-11 02:19Z, plan/living-4-design.md A): whether a player's typed line gives its word to
# hand the listener something later, or to come and find them, is a fact about the player's words, read the way
# buy-words reads a buy: several small facts, and the line is a promise only where every one says so (PROMISE_IS). It
# ships only if its blind read passes.
PROMISE_READ = (("time words", None),  # free text, copied from the line before the labels: the time reads from its words
                ("line", ("other", "pays back a debt", "speaks of an earlier promise", "gives their word")),
                ("from", ("speaker", "listener", "someone else", "nobody")),
                ("to", ("listener", "speaker", "someone else", "nobody")),
                ("what", ("a visit", "food", "coin", "something else", "nothing")),
                ("count", int),  # a free whole number ("a dozen" is 12); the engine refuses what the body can't cover
                ("where", list),  # the plan's place values (contracts.plan_where), given with each ask
                ("when", ("today", "tomorrow", "a later day", "no day named")))
PROMISE_IS = {"line": "gives their word", "from": "speaker", "to": "listener"}
PROMISE_WHAT = ("food", "coin", "a visit")  # what a promise can hold; anything else opens nothing
PROMISE_WHEN = ("today", "tomorrow")  # with time words; a line with none is "no time said". Anything else opens nothing
CONDITION_VALUES = ("no", "yes")  # the veto (Steering 02:38Z): a yes means no clause opens


def promise_head(where) -> str:
    def val(v):
        return "1" if v is int else '"..."' if v is None else '"' + "|".join(where if v is list else v) + '"'
    return "Reply with JSON only: {" + ",".join(f'"{k}":{val(v)}' for k, v in PROMISE_READ) + "}"


def promise_prompt(who: str, to: str, line: str, where) -> str:
    """The reading's whole prompt: the reply's form, the line as it was said, and what each fact's values mean. The
    engine holds a promise only where every fact agrees (promise_read), and only where the veto reads no."""
    return (f'{promise_head(where)}\n\n{who} (the speaker) said to {to} (the listener): "{line}"\n\n'
            f"time words: the words of the line that say when, copied exactly, or \"\" where it has none.\n"
            f"line: what the line does.\n"
            f"other: a question, an offer (\"want some bread?\"), a request or order to {to} (\"come see me\", \"bring"
            f" me eggs\"), a maybe, plain talk, or a thing handed over right now, as the line is said, with no word of"
            f" later (\"take this\", \"here, have it\", \"it's yours\").\n"
            f"pays back a debt: only where the line has a word of owing (owe, owed, borrowed, back, repay, settle up):"
            f" {who} owes it, borrowed it or is paying {to} back (\"I'll bring the"
            f" coin I owe you\", \"I'll pay you back\"); a promise that says none of that is not a debt.\n"
            f"speaks of an earlier promise: a promise made before, kept, broken, still owed or remembered.\n"
            f"gives their word: {who} says, in this line, that someone will hand something over or come later, not"
            f" now, as a new promise, in any words (\"I'll drop off some apples tonight\", \"you'll get your silver\","
            f" \"i'll look in on you\", \"I'll be at the field for you tonight\", \"gonna send you some\").\n"
            f"from: who will hand it over or come: speaker, listener, someone else, or nobody.\n"
            f"to: who will get it or be visited: listener, speaker, someone else, or nobody.\n"
            f"what: a visit where someone will come to, find, see, visit or meet the other, anywhere; food for anything to"
            f" eat or drink; coin for money; something else for any other thing or help; nothing.\n"
            f"count: how many, as a whole number (\"a dozen\" is 12, \"a couple\" is 2); 1 where the line says no"
            f" number, and 1 for a visit.\n"
            f"where: the place the line names for it, or {where[0]} where it names none.\n"
            f"when: what the time words say, never a guess.\n"
            f"today: the time words name a time today (tonight, by dusk, this afternoon, at noon, later today).\n"
            f"tomorrow: any time tomorrow.\n"
            f"a later day: a day past tomorrow (in a few days, next week).\n"
            f"no day named: no time words, or only vague ones that name no day (sometime, soon, later, eventually).")


def promise_read(out, where) -> dict | None:
    """The promise a reading's parsed reply holds, as the engine takes it: {what, count, when, where}, or None. None
    where any fact says otherwise; where what is not food, coin or a visit; where the count is not a whole number of
    at least 1; or where the line has time words that do not name today or tomorrow (a vague time or a later day: a
    named limit, nothing opens). A line with no time words at all is "no time said"."""
    if not isinstance(out, dict) or any(out.get(k) != v for k, v in PROMISE_IS.items()):
        return None
    words, what, count, place = out.get("time words"), out.get("what"), out.get("count"), out.get("where")
    if not isinstance(words, str) or what not in PROMISE_WHAT or place not in where:
        return None
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        return None
    when = out.get("when") if words.strip(" .,!?\"'") else "no time said"
    if when not in PROMISE_WHEN + ("no time said",):
        return None
    return {"what": what, "count": 1 if what == "a visit" else count, "when": when, "where": place}


def condition_prompt(who: str, to: str, line: str) -> str:
    """The veto (Steering 2026-12-11T02:38Z): one fact, run as `answers` runs. A yes stops a clause; it never opens one."""
    return (f'Reply with JSON only: {{"asks":"{"|".join(CONDITION_VALUES)}"}}\n\n'
            f'{who} said to {to}: "{line}"\n\n'
            f"Does this line ask {to} to do or give anything, now or as a condition? yes: it asks {to} for anything,"
            f" in any words: a thing, a favour, a task, something to do first or in return (\"if you...\", \"once"
            f" you...\", \"...and I'll...\"), or a thing of {to}'s that {who} would buy, pay for or trade for (\"for"
            f" your...\"). no: it asks nothing of {to}.")


def condition_read(out) -> bool:
    """True where the veto stops the clause: a yes, and anything that is not a clear no (a failed call stops it)."""
    return not (isinstance(out, dict) and out.get("asks") == "no")


def yesno_read(out) -> str:
    """The reading's value as the engine takes it: anything but a parsed yes or no is neither."""
    v = out.get("answer") if isinstance(out, dict) else None
    return v if v in YESNO_VALUES[:2] else YESNO_VALUES[2]


def hands_read(out) -> dict | None:
    """The reading as the engine takes it: every field one of its values, or None (nothing is read from the rest)."""
    if not isinstance(out, dict):
        return None
    r = {k: out.get(k) for k in ("act", "owed", "hands", "count")}
    ok = r["act"] in HANDS_ACTS and r["owed"] in HANDS_OWED and r["hands"] in HANDS_VALUES and r["count"] in HANDS_COUNT
    return r if ok else None


def hands_gives(read: dict | None) -> tuple[str, str] | None:
    """(good, count) of a reading the engine acts on, or None: a "gives now" of food or coin that pays nothing back."""
    if read is None or read["act"] != HANDS_ACTS[0] or read["owed"] != HANDS_OWED[0] or read["hands"] not in GIVES:
        return None
    return read["hands"], read["count"]


class Typed:
    def _typed_key(self, key: str) -> bool:
        return bool(self._talk_params()[key])

    def _tap(self, a: dict, to: int, goods: list | None):
        """The player's own act toward villager `to` (a chip, or a typed yes) has just handed them `goods` (food, coin
        or both, in GIVES' order), or (None) was any other act toward them or a line said to them: kept only in a
        `hands` world, on the player's record, until the next one or for the hour an ask waits (ASK_WAIT_TICKS),
        whichever is first. Returns what stood before, None once its hour has passed."""
        if not self._possessed(a) or not self._typed_key("hands"):
            return None
        p, now = self.state["player"], self.state["tick"]
        marks = {k: m for k, m in p.pop("tapped", {}).items() if now < m["until"]}  # the ones still in their hour
        was = marks.pop(str(to), None)
        if goods:
            marks[str(to)] = {"goods": [g for g in GIVES if g in goods], "until": now + ASK_WAIT_TICKS}
        if marks:
            p["tapped"] = marks
        return was and was["goods"]

    def _typed_file(self, a: dict, t: dict, sid: int, text: str, tapped: list | None):
        """The player's typed line `sid` has landed on `t`: file the one reading it gets, for this tick's commit
        round (Sim._commit asks it with the line's private decision and lands it after, in _order). `tapped`: the
        goods a chip of the player's handed `t` just before this line, if that was its last act toward them."""
        if not self._possessed(a) or (not self._typed_key("answers") and not self._typed_key("hands")):
            return
        assert t["id"] not in self.reads, "one line lands on a listener per tick"
        q = next((q for q in self.state["player"].get("asks", []) if q["asker"] == t["id"]), None)
        if q is not None:  # its ask stands: the line is read as an answer to it, and as nothing else
            if not self._typed_key("answers"):
                return
            ask = YESNO_ASKS[q["action"]].format(who=a["name"], price=self._price())
            prompt = yesno_prompt(a["name"], t["name"], ask, text)
            view = {"read": {"who": a["name"], "to": t["name"], "ask": q["action"], "line": text}}
            req = MindRequest("yesno", t["id"], self.state["tick"], prompt, prompt_hash(prompt), view,
                              attempt=YESNO_ATTEMPT)
            data = {"kind": "yesno", "attempt": YESNO_ATTEMPT, "with": a["id"], "ask": q["event"]}
            self.reads[t["id"]] = (req, [sid, q["event"]], tokens(prompt), data, self._yesno_land)
        elif self._typed_key("hands"):
            prompt = hands_prompt(a["name"], t["name"], text)
            view = {"read": {"who": a["name"], "to": t["name"], "line": text}}
            req = MindRequest("hands", t["id"], self.state["tick"], prompt, prompt_hash(prompt), view,
                              attempt=HANDS_ATTEMPT)
            data = {"kind": "hands", "attempt": HANDS_ATTEMPT, "with": a["id"], **({"tapped": tapped} if tapped else {})}
            self.reads[t["id"]] = (req, [sid], tokens(prompt), data, self._hands_land)

    def _typed_body(self, data: dict) -> dict | None:
        """The body whose line a reading read, while its player still holds it; else None (nobody to act for)."""
        p = self.state.get("player")
        return self.state["agents"][data["with"]] if p is not None and p["agent"] == data["with"] else None

    def _yesno_land(self, req, reply, out, data, parents, prompt_tokens):
        """A `yesno` reading lands: its mind event holds what was read, and a yes or no is the player's agree or
        decline, as the chip sends it (Talk._answer), citing the reading. An ask no longer standing is refused as the
        chip's is ("no ask"): it is never answered twice."""
        read = yesno_read(out)
        eid = self._emit_mind(req, reply, {**data, "read": read}, parents, prompt_tokens)
        a, t = self._typed_body(data), self.state["agents"][req.agent_id]
        if read == YESNO_VALUES[2] or a is None:
            return
        action = "agree" if read == YESNO_VALUES[0] else "decline"
        q = next((q for q in self.state["player"].get("asks", []) if q["asker"] == t["id"]), None)
        if q is None or q["event"] != data["ask"]:
            self._receipt(a, eid, action, False, "no ask")
            return
        self._answer(a, eid, action, t["id"])

    def _hands_land(self, req, reply, out, data, parents, prompt_tokens):
        """A `hands` reading lands: its mind event holds what was read. A "gives now" of food or coin that pays
        nothing back hands over the count read: the body's settle where it is exactly what settle would hand this
        villager, else a gift. A count the body cannot cover is refused and nothing moves."""
        read = hands_read(out)
        eid = self._emit_mind(req, reply, {**data, "read": read or {}}, parents, prompt_tokens)
        a, t, gives = self._typed_body(data), self.state["agents"][req.agent_id], hands_gives(read)
        if gives is None or a is None or gives[0] in data.get("tapped", ()):  # the words of the chip's gift: no more moves
            return
        what, count = gives
        have, to = a["inv"][what], {"to": t["id"]}
        n = have if count == "all" else int(count)
        if not self._near(a, t):  # the listener's own reply of this tick took it away, or to bed, after the line landed
            self._receipt(a, eid, GIVES[what], False, "target not here", extra=to)
        elif t["asleep"]:
            self._receipt(a, eid, GIVES[what], False, "target asleep", extra=to)
        elif n < 1 or n > have:
            self._receipt(a, eid, GIVES[what], False, f"no {what} to give", extra=to)
        elif self._settle_what(a, t["id"]) == {what: n}:
            self._settle_act(a, eid, t["id"])
        else:
            rid = self._give(a, t, GIVES[what], eid, n)
            self._buy_paid(t, parents[0], what, n, rid)  # buy-words: coin this line has handed its listener
