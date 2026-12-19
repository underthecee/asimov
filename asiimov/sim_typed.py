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
           that settle, citing the reading's event. Player symmetry (Steering 2026-12-11 16:15Z, after part B): any
           other give of a good the body owes them is paid toward that debt, as a villager's is (Contracts._pay); only
           what is past it, or a good it doesn't owe them, is a gift. The listener's answer says so in the ledger's
           words (gift_said), whether the words or a chip handed it over.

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

from .claims import refused_x
from .interpret import GOODS, INTERPRET_LINE
from .memory import prompt_hash, tokens
from .minds import MindRequest
from .sim_base import ASK_WAIT_TICKS, _is_int, offer_side
from .sim_talk import is_price_inquiry

YESNO_ATTEMPT, HANDS_ATTEMPT = 10, 11  # the readings' mind events, found by the listener, the tick and these
YESNO_VALUES = ("yes", "no", "neither")
YESNO_HEAD = 'Reply with JSON only: {"answer":"' + "|".join(YESNO_VALUES) + '"}'
# what a villager's ask of the player's body asked, by the ask's action (Talk._hold_ask), in the read's own words
YESNO_ASKS = {"ask_food": "for some of {who}'s food",
              "buy_from": "to sell them some food for {price} coin",
              "ask_kin": "for some food, as family",
              "trade": "to sell them some of what {who} makes"}


def sayback_prompt(who: str, to: str, question: str, text: str) -> str:
    return (f'{YESNO_HEAD}\n\n{to} asked {who}: "{question}"\n{who} replied: "{text}"\n\n'
            'Does the reply confirm those exact terms? yes confirms them outright. no rejects them. '
            'Changes, conditions and uncertainty are neither.')


def yesno_prompt(who: str, to: str, ask: str, line: str) -> str:
    """who: the player's body. to: the villager whose ask stands. ask: what it asked, in words."""
    return (f'{YESNO_HEAD}\n\n{to} asked {who} {ask}.\n{who} then said to {to}: "{line}"\n\n'
            f"Does {who}'s line answer what {to} asked? yes: {who} agrees and lets {to} have it now, in any words,"
            f" gladly or grudgingly. no: {who} refuses or says they cannot, in any words, kindly or not. neither: the"
            f" line does not settle it: it asks something back, sets a condition or a price that was not asked, puts"
            f" it off until later, or talks of something else.")


HANDS_ACTS = ("gives now", "asks for", "offers", "promises later", "trades", "tells", "other")
PLAIN_ACTS = ("tells", "other")  # a reading of plain talk: it may veto an act, never cause one
NOTHING_CHANGES = (
    " Nothing changes hands in this talk. Do not claim you handed over coin, food, or goods, or that a deal is settled."
    " Do not thank them for or claim you received a gift or item that did not arrive."
    " If they ask whether you handed something over or claim something moved, say plainly that nothing changed hands."
)  # the tail of a line read as plain talk (Typed._plain_line)
HANDS_OWED = ("no", "yes")
HANDS_VALUES = ("food", "coin", "unnamed", "nothing")
HANDS_COUNT = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "all")
HANDS_HEAD = ('Reply with JSON only: {"act":"' + "|".join(HANDS_ACTS) + '","owed":"' + "|".join(HANDS_OWED)
              + '","hands":"' + "|".join(HANDS_VALUES) + '","count":"' + "|".join(HANDS_COUNT) + '"}')
GIVES = {"food": "give_food", "coin": "give_coin"}  # the act a read hand-over is, by its good
GIVES_GOOD = {v: k for k, v in GIVES.items()}  # and the good a give hands over
READ_EVENTS = ("mind_yesno", "mind_hands")  # the readings' mind events; a receipt whose first parent is one was sent by it


def quote_prompt(who: str, to: str, quote: str, line: str) -> str:
    """two-step buy: who: the player's body. to: the villager whose quote stands. quote: its words (sim_talk.QUOTE).
    The yes side is the player's own: it takes the food at that price now."""
    return (f'{YESNO_HEAD}\n\n{to} said to {who}: "{quote}"\n{who} then said to {to}: "{line}"\n\n'
            f"Does {who}'s line answer what {to} offered? yes: {who} takes it now, at that price, in any words, gladly or"
            f" grudgingly. no: {who} turns it down, in any words, kindly or not. neither: the line does not settle it:"
            f" it bargains or names another price, asks for something else instead, asks something back, puts it off"
            f" until later, or talks of something else.")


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


def gift_said(who: str, gift: dict) -> str:
    """The refused gift (Steering 2026-12-11 04:52Z, plan/living-main-steering.md): what a line the `hands` reading
    read as a gift did, in the ledger's words, for its answer's tail (Typed._gift_line). Never the food-ask decision.
    Player symmetry (Steering 2026-12-11 16:15Z): where the give, the words' or the chip's they speak of, paid toward
    what the body owes the listener (`paid`), the engine's payment line: how much, toward which promise, whether it
    was the last of it, and what past it was a gift."""
    what, n, have = gift["hands"], gift["n"], gift["have"]
    amount = f"all their {what}" if gift["count"] == "all" else f"{n} {what}"
    p = gift.get("paid")
    if p is not None:  # player symmetry (Steering 2026-12-11 16:15Z): the engine's line for what paid a debt
        did, now = (f"{who} has just paid you", "") if gift["tapped"] else (f"{who} paid you", " just now")
        if p["whole"]:
            line = f" {did} the {p['of']} they owed you{now}."
        elif p["still"]:
            line = f" {did} {p['pays']}{now}, toward the {p['of']} they owe you; they still owe you {p['still']}."
        else:
            line = f" {did} {p['pays']}{now}, the last of the {p['of']} they owed you."
        return line + (f" The other {p['extra']} is a gift." if p["extra"] else "")
    if gift["tapped"]:
        return f" {who} has just handed you {what}."
    if gift["ok"]:
        return f" {who} handed you {amount} just now."
    if gift["why"] == f"no {what} to give":
        return f" {who} offered you {amount} but had {'none' if have < 1 else f'only {have}'} to hand over. Nothing changed hands."
    return f" {who} offered you {amount}. Nothing changed hands."


def refused_note(who: str, why: str, g: str, count: str) -> str:
    """refused-gift memory (Steering 2026-12-12 00:23Z, plan/three-cores-steering.md): the note its receiver keeps of
    a typed gift the engine refused (Typed._gift_refused), naming the reason the receipt holds (L50: never one fixed
    sentence for every case). A paid run's receivers told such words as a gift that happened (research/ledger-core/
    failed-give/README.md): their notes held only what was said."""
    amount = f"all their {g}" if count == "all" else f"{count} {g}"
    if why == f"no {g} to give":
        return (f"{who} offered me all their {g} but had none to hand over. Nothing changed hands." if count == "all"
                else f"{who} offered me {amount} but didn't have it to hand over. Nothing changed hands.")
    left = "fallen asleep" if why == "target asleep" else "left"
    return f"{who} offered me {amount}, but I had {left} before it was handed over. Nothing changed hands."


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


# Engine 156 (P0-3a, plan 02 F10; the prior audit's M5, p3#1918: "That was the 2 wood I promised you" said after the
# wood was handed over was read `gives` and refused "no wood to give", and the listener's memory said "Nothing changed
# hands"): a typed give of more than the body holds, of a good it handed this listener within the hour
# (NARRATION_TICKS: a `kept`, `mended`, `deal` or a `gave` / `paid` receipt, handed_lately), is talk about that handover.
# Nothing is refused and no note is written: the listener answers it from the ledger. A seam: False for 155.
NARRATION_GUARD = True
NARRATION_TICKS = ASK_WAIT_TICKS  # an hour


def handed_lately(events, upto: int, giver: int, to: int, what: str, since: int) -> bool:
    """Engine 156 (P0-3a): whether `giver` handed `to` some `what` in an event before `upto` and at tick `since` or
    later: a `kept` or `mended` that gives it, a `deal` that moved it from one to the other, or a `gave` or `paid`
    receipt that names it. Read off the log (newest first), so the checker reads it the same way."""
    for i in range(min(upto, len(events)) - 1, -1, -1):
        e = events[i]
        if e.tick < since:
            return False
        d = e.data
        if e.kind in ("kept", "mended") and e.actor == giver and d.get("to") == to \
                and (d.get("gives") or {}).get(what, 0) > 0:
            return True
        if e.kind == "deal" and d.get("ok") and (
                (d.get("from") == giver and d.get("to") == to and (d.get("gives") or {}).get(what, 0) > 0)
                or (d.get("to") == giver and d.get("from") == to and (d.get("gets") or {}).get(what, 0) > 0)):
            return True
        if e.kind == "receipt" and e.actor == giver and d.get("ok") and d.get("to") == to \
                and d.get("why") in ("gave", "paid") and type(d.get(what)) is int and d[what] > 0:
            return True
    return False


def typed_gift(event) -> tuple[str, str] | None:
    """The one immediate transfer a hands or unified reading can authorize."""
    if event.kind == "mind_hands":
        return hands_gives(event.data.get("read") or None)
    if event.kind == "mind_interpret":
        act = event.data.get("act") or {}
        if act.get("act") == "gives" and act.get("when") == "now" and act.get("by") == "speaker" \
                and act.get("sure") == "clear" and act.get("what") in GOODS:
            return act["what"], act["count"]
    return None


class Typed:
    def _typed_key(self, key: str) -> bool:
        return bool(self._talk_params()[key])

    def _tap(self, a: dict, to: int, goods: list | None):
        """The player's act toward villager `to` (a chip or a typed yes) just handed them `goods` in GOODS' order,
        or (None) was any other act toward them or a line said to them. Kept only in a
        `hands` world, on the player's record, until the next one or for the hour an ask waits (ASK_WAIT_TICKS),
        whichever is first. Returns what stood before, None once its hour has passed."""
        if not self._possessed(a) or not self._typed_key("hands"):
            return None
        p, now = self.state["player"], self.state["tick"]
        marks = {k: m for k, m in p.pop("tapped", {}).items() if now < m["until"]}  # the ones still in their hour
        was = marks.pop(str(to), None)
        if goods:
            marks[str(to)] = {"goods": [g for g in GOODS if g in goods], "until": now + ASK_WAIT_TICKS}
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
            if q["action"] == "sayback":
                question = self.events[q["event"]].data["question"]
                prompt = sayback_prompt(a["name"], t["name"], question, text)
            elif q["action"] in ("sell_to", "deal_quote"):  # two-step buy/deal: answers the seller's quote in its words
                prompt = quote_prompt(a["name"], t["name"], q["quote"], text)
            else:
                prompt = yesno_prompt(a["name"], t["name"], YESNO_ASKS[q["action"]].format(who=a["name"], price=self._price()), text)
            talk = self._talk_params()
            view = {"read": {"who": a["name"], "to": t["name"], "ask": q["action"], "line": text},
                    **({"tapped": tapped} if tapped and talk["acts"] and talk["sayback"] and talk["buy"] else {})}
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

    def _gift_line(self, a: dict, sid: int | None) -> dict | None:
        """The refused gift (Steering 2026-12-11 04:52Z): where the `hands` reading of the player's line `sid` to `a`
        read a gift of food or coin made now (hands_gives), what came of it: the reading's event, the good and count
        read, whether it moved (its receipt), why not, and what the body holds; else None. Such a line's answer gets
        no food-ask decision: its tail says what happened (gift_said)."""
        if sid is None or not self._typed_key("hands"):
            return None
        tick, m = self.events[sid].tick, None
        for e in reversed(self.events):
            if e.tick < tick:
                return None
            if e.parents[:1] == [sid] and e.actor == a["id"] and (gives := typed_gift(e)):
                m = e
                break
        if m is None:
            return None
        what, count = gives
        body = self.state["agents"][self.events[sid].actor]
        r = next((e for e in self.events[m.id + 1:] if e.kind == "receipt" and e.parents[:1] == [m.id]), None)
        ok = r is not None and r.data["ok"]
        if r is None and ((what not in GIVES and what not in m.data.get("tapped", ()))
                          or any(e.kind == "unheld" and m.id in e.parents for e in self.events[m.id + 1:])):
            return None  # world lacks this good or vetoed trade-payment: _tw_unheld logged it instead of a receipt
        if ok and r.data["action"] == "offer" and len(r.parents) >= 2 and self.events[r.parents[1]].kind == "deal":
            n = self.events[r.parents[1]].data["gives"][what]
        elif ok and _is_int(r.data.get(what)):
            n = r.data[what]
        else:
            n = body["inv"].get(what, 0) if count == "all" else int(count)
        tapped = r is None and what in m.data.get("tapped", ())
        paid = self._paid_said(r if ok else self._tapped_paid(body["id"], a["id"], what, sid) if tapped else None)
        return {"event": m.id, "hands": what, "count": count, "n": n, "have": body["inv"].get(what, 0), "ok": ok,
                "tapped": tapped, "why": r.data["why"] if r is not None else None, **({"paid": paid} if paid else {})}

    def _tapped_paid(self, body: int, to: int, what: str, sid: int):
        """The give or settle behind a live tap. A yes (chip or typed) replaces the tap without paying a debt."""
        tick = self.events[sid].tick
        for i in range(sid - 1, -1, -1):
            e = self.events[i]
            if e.tick <= tick - ASK_WAIT_TICKS:
                break
            if e.kind != "receipt" or e.actor != body or e.data.get("to") != to or not e.data["ok"]:
                continue
            if e.data["action"] == "agree":
                return None
            if e.data["action"] in (GIVES.get(what), "settle") and e.parents and self.events[e.parents[0]].kind == "act":
                return e
        return None

    def _paid_said(self, r) -> dict | None:
        """player symmetry: what receipt `r` paid toward a debt, for the listener's tail (gift_said), where it did: a
        give paid toward it (part B), or the body's settle (the chip's, or a typed give of exactly what settle would
        hand). How much it paid, of which promise's goods, what is still owed of them after it (none: it was the
        last), whether it paid the whole at once, and what past it was a gift; None for any other receipt."""
        d = r.data if r is not None else {}
        if d.get("action") == "settle" and d["ok"]:
            word = next((self.events[p] for p in r.parents[1:] if self.events[p].kind in ("kept", "mended")), None)
            if word is None:
                return None
            cid, i = word.data["contract"], word.data["clause"]
            terms = self.events[cid].data["clauses"][i]["what"]
            earlier = word.data.get("payments", [])
            pays, still, extra = self._left(terms, earlier), {}, 0  # settle hands what the gives before it left owed
        elif d.get("why") == "paid":
            g = GIVES_GOOD[d["action"]]
            cid, i = d["toward"]
            terms = self.events[cid].data["clauses"][i]["what"]
            earlier = [x for x in self._payments(cid, i) if x < r.id]
            pays, still, extra = {g: d["pays"]}, self._left(terms, [*earlier, r.id]), d[g] - d["pays"]
        else:
            return None
        if not pays:  # (a broken promise to come, made good by a settle: no goods)
            return None
        return {"pays": offer_side(pays), "of": offer_side(terms), "still": offer_side(still) if still else "",
                "whole": not earlier and not still,
                "extra": offer_side({GIVES_GOOD[d["action"]]: extra}) if extra > 0 else ""}

    def _plain_line(self, a: dict, sid: int | None) -> int | None:
        """The reading of the player's line `sid` to `a` that found plain talk (`hands` telling/other, or unified
        `mind_interpret` chat/tells/answers), as that reading's event; else None. Only ever a veto: such a line gets
        no private decision, no hearing and no record of asks, so nothing of the listener's moves for it."""
        talk = self._talk_params()
        if sid is None or not talk.get("hands"):
            return None
        tick = self.events[sid].tick
        unified = bool(talk["acts"] and talk["sayback"])
        for e in reversed(self.events):
            if e.tick < tick:
                return None
            if e.kind == "mind_hands" and e.parents[:1] == [sid] and e.actor == a["id"]:
                return e.id if (e.data.get("read") or {}).get("act") in PLAIN_ACTS else None
            if unified and e.kind == "mind_interpret" and e.data.get("attempt") == INTERPRET_LINE \
                    and e.parents[:1] == [sid] and e.actor == a["id"]:
                rd = e.data.get("read") or {}
                return e.id if rd.get("act") in ("chat", "tells", "answers") \
                    or is_price_inquiry(rd, self.events[sid].data.get("text", "")) else None
            if unified and e.kind == "mind_yesno" and e.parents[:1] == [sid] and e.actor == a["id"]:
                return e.id if e.data.get("read") == YESNO_VALUES[2] else None
        return None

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
        if a is None:
            return
        if read == YESNO_VALUES[2]:
            talk = self._talk_params()
            if talk["acts"] and talk["sayback"] and talk["buy"]:
                q = next((x for x in self.state["player"].get("asks", [])
                          if x["asker"] == t["id"] and x["event"] == data["ask"]), None)
                if q is not None and q["action"] in ("trade", "sell_to", "deal_quote"):
                    self._interp_file(a, t, parents[0], req.view["read"]["line"], INTERPRET_LINE, t["id"],
                                      tapped=req.view.get("tapped"), record_said=False)
            return
        action = "agree" if read == YESNO_VALUES[0] else "decline"
        q = next((q for q in self.state["player"].get("asks", []) if q["asker"] == t["id"]), None)
        if q is None or q["event"] != data["ask"]:
            self._receipt(a, eid, action, False, "no ask")
            return
        if action == "agree" and q["action"] in ("sell_to", "deal_quote"):  # two-step buy/deal: a yes naming less coin
            due = q["price"] - q["paid"] if q["action"] == "sell_to" else q["gives"].get("coin", 0)
            if due > 0:
                from .sim_talk import coin_named  # takes nothing: the engine never takes more coin than words offered
                named = coin_named(req.view["read"]["line"])
                if named and max(named) < due:
                    self._receipt(a, eid, action, False, "price", extra={"to": t["id"]})
                    return
        self._answer(a, eid, action, t["id"])

    def _gift_refused(self, a: dict, t: dict, eid: int, sid: int, what: str, count: str, why: str):
        """A typed gift of `what` (the count read) from the player's body `a` to `t`, read from line `sid` by reading
        `eid`, refused for `why`: nothing moves. refused-gift memory (Steering 2026-12-12 00:23Z): from the receipt
        on, the receiver's note says what came of the words, with the receipt's reason (refused_note), and the `said`
        claim the line made, in every holder's hands, carries it at every hop (claims.refused_x), so the line is never
        told on as a gift that happened."""
        self._receipt(a, eid, GIVES[what] if what in GIVES else "offer", False, why, extra={"to": t["id"]})
        self._note(t["id"], refused_note(a["name"], why, what, count))
        x = refused_x(why, what, count)
        for o in self.state["agents"]:
            for c in o.get("claims", ()):
                if c["origin"] == sid and c["k"] == "said":
                    c["x"] = x

    def _hands_land(self, req, reply, out, data, parents, prompt_tokens):
        """A `hands` reading lands: its mind event holds what was read. A "gives now" of food or coin that pays
        nothing back hands over the count read: the body's settle where it is exactly what settle would hand this
        villager, else a give, paid toward what the body owes them of that good (player symmetry) and a gift past
        it. A count the body cannot cover is refused and nothing moves."""
        read = hands_read(out)
        eid = self._emit_mind(req, reply, {**data, "read": read or {}}, parents, prompt_tokens)
        a, t, gives = self._typed_body(data), self.state["agents"][req.agent_id], hands_gives(read)
        if read is not None and read["act"] in PLAIN_ACTS:  # two-step buy (Steering 2026-12-11 01:56Z): read as plain
            self._buy_plain(t, parents[0], eid)  # talk, the line is no buy: no quote, no sale
        if gives is None or a is None or gives[0] in data.get("tapped", ()):  # the words of the chip's gift: no more moves
            return
        self._typed_give(a, t, eid, parents[0], *gives)

    def _narrates(self, a: dict, t: dict, what: str, n: int, have: int) -> bool:
        """Engine 156 (P0-3a, NARRATION_GUARD): whether a typed give of `n` `what` the body holds only `have` of is
        talk about a handover to `t` within the hour (handed_lately), not one to refuse."""
        return NARRATION_GUARD and (n < 1 or n > have) and handed_lately(
            self.events, len(self.events), a["id"], t["id"], what, self.state["tick"] - NARRATION_TICKS)

    def _typed_give_good(self, a: dict, t: dict, eid: int, sid: int, what: str, count: str):
        """Apply a typed gift of any non-food/coin village good (wood, tools, remedy, etc.)."""
        have = a["inv"][what]
        n = have if count == "all" else int(count)
        if not self._near(a, t):
            self._gift_refused(a, t, eid, sid, what, count, "target not here")
        elif t["asleep"]:
            self._gift_refused(a, t, eid, sid, what, count, "target asleep")
        elif self._narrates(a, t, what, n, have):
            return  # Engine 156 (P0-3a): talk about the handover; the listener answers it as words
        elif n < 1 or n > have:
            self._gift_refused(a, t, eid, sid, what, count, f"no {what} to give")
        elif self._settle_what(a, t["id"]) == {what: n}:
            self._settle_act(a, eid, t["id"])
        else:
            self._offer_gift(a, t, eid, {what: n}, {what: n})

    def _typed_give(self, a: dict, t: dict, eid: int, sid: int, what: str, count: str):
        """Apply the reading once, using the same settlement, refusal and payment rules for both readers."""
        have = a["inv"][what]
        n = have if count == "all" else int(count)
        if not self._near(a, t):  # the listener's own reply of this tick took it away, or to bed, after the line landed
            self._gift_refused(a, t, eid, sid, what, count, "target not here")
        elif t["asleep"]:
            self._gift_refused(a, t, eid, sid, what, count, "target asleep")
        elif self._narrates(a, t, what, n, have):
            return  # Engine 156 (P0-3a): talk about the handover; the listener answers it as words
        elif n < 1 or n > have:
            self._gift_refused(a, t, eid, sid, what, count, f"no {what} to give")
        elif self._settle_what(a, t["id"]) == {what: n}:  # player symmetry: the give of exactly what settle hands,
            self._settle_act(a, eid, t["id"])                  # the whole debt it picks, is that settle, as before
        else:  # player symmetry (Steering 2026-12-11 16:15Z): a give of a good the body owes them pays toward it
            rid = self._give(a, t, GIVES[what], eid, n, pay=True)
            r = self.events[rid]
            if r.data["action"] == "settle":  # Engine 156 (P0-2): it settled what it covered; only the deal's surplus
                gift = sum(self.events[p].data["gives"].get(what, 0) for p in r.parents  # is a gift
                           if self.events[p].kind == "deal") if r.data["ok"] else 0
            else:
                gift = n - r.data.get("pays", 0)  # buy-words: coin this line has handed its listener as a
            if gift > 0:  # gift, past any debt it paid; coin that paid a debt is no payment toward a sale
                self._buy_paid(t, sid, what, gift, rid)
