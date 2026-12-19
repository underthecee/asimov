"""Face-to-face readings (plan/interpret-design.md). The optional `interpret` stake files a reading as a line
is said. A shadow reading lands two ticks later as `mind_interpret`, or as `late` if it is still outstanding.
Two-way waits for the player's reading because it can book a promise.

With sayback the player's line is read in the same commit. A standing ask takes only a yes/no. With acts
as well, that single reading supplies any private decision or immediate gift. A villager's reply reading
then waits at its due tick so worker timing cannot change the log. Replay serves every reading from the
record. These rows are tuning data only, never blind rows (L62)."""
import json
from dataclasses import asdict

from . import acts, calls
from .claims import day_name
from .events import canonical
from .facts import Between, asks_by
from .interpret import (DEAL_ACTS, EARLIER, GOODS, INTERPRET_LINE, INTERPRET_REPLY, NO_PLACE, OFF_LIST, PLACE_WORDS,
                        home, interpret_prompt, interpret_read, places, standing_words)
from .memory import prompt_hash, tokens
from .minds import MindReply, MindRequest, due_reply
from .sim_base import TICKS_PER_DAY, offer_side
from .sim_deals import OFFERS_PER_DAY
from .sim_talk import BUY_MOVE, DEAL_MOVE, DEAL_QUOTE, LINE_ATTEMPTS, SELL_TO, TYPED_MOVE, buy_words
from .sim_typed import GIVES, YESNO_ASKS, typed_gift

LAND_TICKS = 2  # a shadow reading lands this many ticks after its line: time enough to come back off the path
ASK_FOOD = ("ask_food", "ask_kin")  # a villager's standing ask of the body for food, as the reading's rows hold one;
# the others (a wish to buy food, trade-1's supply buy) are said in the words the yes/no reading has for them
# Engine 156 (P0-3b, F21): a `gives` reading of a line put as a question ("Want my old one?", "Need some food?") is an
# offer, not a handover. It is put to the listener as a dialogue deal that wants nothing back (the existing ask path):
# nothing moves until the listener says yes and the speaker hands it over on that yes (Talk._deal_quote_settle). A
# plain statement ("Here's a food for you.") still gives at once, and so does a give of a good the speaker owes the
# listener (a repayment asks no one's leave; Talk._give settles it first). A seam: False for 155.
QUESTION_GIFTS = True
QUESTION_END = " \t\n\"'\u201d\u2019)]"


def put_as_question(text) -> bool:
    """Engine 156 (P0-3b): whether a line's words end in a question mark, closing quotes and brackets aside."""
    return isinstance(text, str) and text.rstrip(QUESTION_END).endswith("?")


def question_gift_sides(act: dict, have: int) -> tuple[dict, dict] | None:
    """Engine 156 (P0-3b): a question gift's dialogue deal sides (gives, gets): the gift, and nothing wanted back.
    None for a count the speaker doesn't hold (talk about a handover, or a give to refuse, as before)."""
    count, what = act.get("count"), act.get("what")
    n = have if count == "all" else int(count) if isinstance(count, str) and count.isdigit() else 0
    return ({what: n}, {}) if 1 <= n <= have else None


class Interpret:
    def _interpreting(self) -> bool:
        return bool(self._talk_params().get("interpret"))

    def _interp_pair(self, a: dict, b: dict) -> str:
        return "-".join(str(x) for x in sorted((a["id"], b["id"])))

    def _interp_said(self, a: dict, b: dict, words: str):
        """Keep the line among the last EARLIER said between the two, for the next reading's `Earlier`."""
        lines = self.state.setdefault("interp_lines", {}).setdefault(self._interp_pair(a, b), [])
        lines.append([a["id"], words])
        del lines[:-EARLIER]

    def _interp_slots(self, at: int | None, due: int, place: str | None, speaker: dict, listener: dict) -> dict:
        """A clause's place and time as a standing item holds them: a map place or one of the two homes (another
        home is off the reading's list), the day from now, and the hour where the clause has a time."""
        tick = self.state["tick"]
        where = PLACE_WORDS.get(place) if place in PLACE_WORDS else home(speaker["name"]) \
            if place == speaker["home"] else home(listener["name"]) if place == listener["home"] \
            else OFF_LIST if place else NO_PLACE
        when = at if at is not None else due
        days = when // TICKS_PER_DAY - tick // TICKS_PER_DAY
        day = {0: "today", 1: "tomorrow", 2: "day after tomorrow"}.get(days, "another day")
        hour = str((when % TICKS_PER_DAY) // 6) if at is not None else "not said"
        return {"where": where, "day": day, "hour": hour}

    def _interp_standing(self, f: Between, speaker: dict, listener: dict) -> list[str]:
        """What stands between the two as the line is said, in the engine's words (interpret.standing_words): an ask
        or a quote of the villager's standing with the player's body, and every open clause between them."""
        items = []
        body, villager = (speaker, listener) if f.body == speaker["id"] else (listener, speaker)
        for q in asks_by(f, villager["id"]):
            side = "speaker" if q.asker == speaker["id"] else "listener"
            if q.action == "sell_to":  # the two-step buy: the villager's quote
                items.append({"kind": "quote", "by": side, "what": "food", "count": 1, "price": q.price - q.paid})
            elif q.action == DEAL_QUOTE and q.gives and q.gets:
                g, w = dict(q.gives), dict(q.gets)
                terms = (f"if they want to buy {offer_side(w)} for {g['coin']} coin" if list(g) == ["coin"]
                         else f"if they want to sell {offer_side(g)} for {w['coin']} coin" if list(w) == ["coin"]
                         else f"to trade {offer_side(w)} for {offer_side(g)}")
                items.append({"kind": "asked", "by": side, "words": terms})
            elif q.action in ASK_FOOD:
                items.append({"kind": "ask", "by": side, "what": "food", "count": 1})
            elif q.action in YESNO_ASKS:
                items.append({"kind": "asked", "by": side, "words": YESNO_ASKS[q.action].format(
                    who=body["name"], price=self._price())})
        for c in f.clauses if f.contracts else ():
            side = "speaker" if c.by == speaker["id"] else "listener"
            slots = self._interp_slots(c.at if c.tw != "soon" else None, c.due, c.place, speaker, listener)
            if c.tw in ("day", "soon"):
                slots["hour"] = "not said"
                if c.tw == "soon":
                    slots["day"] = "not said"
            if c.kind == "come":
                items.append({"kind": "promise", "by": side, "what": "visit", "count": 1, **slots})
            else:
                for g in GOODS:
                    if c.what.get(g):
                        items.append({"kind": "promise", "by": side, "what": g, "count": c.what[g], **slots})
        return [self._interp_words(i, speaker["name"], listener["name"]) for i in items]

    @staticmethod
    def _interp_words(item: dict, speaker: str, listener: str) -> str:
        if item["kind"] == "asked":  # an ask the reading's rows don't hold, in the yes/no reading's words for it
            by, other = (speaker, listener) if item["by"] == "speaker" else (listener, speaker)
            return f"{by} asked {other} {item['words']}, and {other} hasn't answered."
        return standing_words(item, speaker, listener)

    def _deal_prices(self) -> dict[str, int]:
        return {"food": self._price(), **{g: self._good_price(g) for g in (self._goods() or {}).get("items", {})}}

    def _interp_file(self, speaker: dict, listener: dict, eid: int, line: str, attempt: int, agent: int, tapped=None,
                     record_said: bool = True):
        """Build the prompt at the time of the line and file it for this commit or for _interp_fly."""
        tick = self.state["tick"]
        names = {a["id"]: a["name"] for a in (speaker, listener)}
        history = self.state.get("interp_lines", {}).get(self._interp_pair(speaker, listener), [])
        if not record_said and history and history[-1] == [speaker["id"], line]:
            history = history[:-1]
        before = [(names[who], words) for who, words in history]
        where = places(speaker["name"], listener["name"], {k for k in PLACE_WORDS if k in self.map["places"]})
        m = (tick % TICKS_PER_DAY) * 10
        now = f"{day_name(tick, TICKS_PER_DAY)}, {m // 60:02d}:{m % 60:02d}"
        wide = attempt == INTERPRET_LINE and self._talk_params()["sayback"]
        deals = wide and bool(self._talk_params()["acts"]) and bool(self._talk_params()["buy"])
        f = self._facts(speaker["id"], listener["id"])
        prompt = interpret_prompt(speaker["name"], listener["name"], line, before,
                                  self._interp_standing(f, speaker, listener), now, where, m // 60, legacy=not wide,
                                  deals=deals)
        view = {"interpret": {"line": eid, "speaker": speaker["id"], "listener": listener["id"], "where": where}}
        if wide:
            view["interpret"]["sayback"] = 1
            if deals:
                view["interpret"]["deals"] = 1
            if tapped and self._talk_params()["acts"]:
                view["interpret"]["tapped"] = tapped
        req = MindRequest("interpret", agent, tick, prompt, prompt_hash(prompt), view, attempt=attempt)
        if record_said:
            self._interp_said(speaker, listener, line)
        if wide:
            self._interp_now.append(req)  # same commit as hands, before the listener can answer
            return
        fields = calls.frozen(asdict(req), "interpreting")
        self.state.setdefault("interpreting", {})[str(eid)] = {"req": canonical(fields), "due": tick + LAND_TICKS}

    def _interp_line(self, a: dict, t: dict, sid: int, text: str, tapped=None):
        """The player's body `a` said `text` to villager `t` (the `said` event `sid`)."""
        if self._interpreting() and self._possessed(a):
            if self._talk_params()["sayback"] and self._asking(t, a["id"]):
                self._interp_said(a, t, text)  # yesno owns this line, never draft a second promise from it
            else:
                self._interp_file(a, t, sid, text, INTERPRET_LINE, t["id"], tapped)

    def _interp_reply(self, a: dict, sp: dict, rid: int, says: str, apart: bool):
        """Villager `a` answered the player's body `sp` aloud (the `reply` event `rid`), within reach."""
        if self._interpreting() and says and not apart and self._possessed(sp) and not self._possessed(a):
            self._interp_file(a, sp, rid, says, INTERPRET_REPLY, a["id"])

    def _interp_fly(self) -> dict:
        """Called only by Sim._commit, beside the vow readings: sends every filed reading not out yet, and returns
        those due now as {line event: (request, reply)}. Only the original shadow may expire as `late`.
        Two-way waits for the player's word. Core v2 also waits for the villager's recorded reading."""
        st, tick = self.state, self.state["tick"]
        filed = st.get("interpreting", {})
        for key in sorted((k for k in filed if int(k) not in self._ifut), key=int):
            self._ifut[int(key)] = self._send(MindRequest(**json.loads(filed[key]["req"])))
        due = {}
        for key in sorted((k for k, f in filed.items() if f["due"] <= tick), key=int):
            f, eid = filed.pop(key), int(key)
            req = MindRequest(**json.loads(f["req"]))
            fut = self._ifut.pop(eid)
            talk = self._talk_params()
            wait = (talk["acts"] and talk["sayback"]) or (req.attempt == INTERPRET_LINE and self._twoway())
            if self.expected is None and (fut.cancelled() or not fut.done()) and not wait:
                fut.cancel()
                due[eid] = (req, MindReply("", getattr(self.mind, "model", "unknown"), {"temperature": 0}, "late"))
                continue
            reply = due_reply(self.mind, req, fut, replaying=self.expected is not None)
            due[eid] = (req, reply)
        if not st.get("interpreting", True):
            del st["interpreting"]
        return due

    def _interp_land(self, req: MindRequest, reply: MindReply, out):
        """Record the reading with its line, then route a two-way player line through the ledger."""
        v = req.view["interpret"]
        deals = bool(v.get("deals"))
        failed = reply.finish_reason in ("error", "late") or (v.get("sayback") and reply.finish_reason == "length")
        line = self.events[v["line"]].data["text"] if v.get("sayback") else None
        read = None if failed else interpret_read(out, v["where"], legacy=not v.get("sayback"), deals=deals, line=line)
        data = {"kind": "interpret", "attempt": req.attempt, "line": v["line"], "speaker": v["speaker"],
                "listener": v["listener"], "filed": req.tick, "read": read or {}}
        p = self._talk_params()
        price = None
        if v.get("sayback") and p["acts"]:
            a, t = (self.state["agents"][v[k]] for k in ("speaker", "listener"))
            price = self._price() if p["buy"] and buy_words(line) else None
            prices = self._deal_prices() if deals else None
            data["act"] = acts.from_interpret(read, a["name"], t["name"], self.map["places"], price=price,
                                              prices=prices) or {}
            if v.get("tapped"):
                data["tapped"] = v["tapped"]
        rid = self._emit_mind(req, reply, data, [v["line"]], tokens(req.prompt))
        if req.attempt == INTERPRET_LINE and self._twoway():
            self._tw_land(v, read, rid, req.tick, sale=price is not None)

    def _question_gift(self, a: dict, t: dict, sid: int, act: dict) -> tuple[dict, dict] | None:
        """Engine 156 (P0-3b): the dialogue deal a `gives` reading of line `sid` puts to `t` where that line is a
        question (QUESTION_GIFTS): its sides, or None where the reading gives (or is refused, or is talk) as before."""
        if not QUESTION_GIFTS or not put_as_question(self.events[sid].data.get("text")):
            return None
        what = act.get("what")
        if what not in self._counts():
            return None
        owed = self._settle_what(a, t["id"])
        if owed is not None and owed.get(what):
            return None  # a repayment asks no one's leave: the give settles what it owes first (Talk._give)
        return question_gift_sides(act, a["inv"][what])

    def _interp_deal(self, a: dict, t: dict, rid: int, sid: int, act: dict, give: dict, want: dict):
        """An interpreted deal (or, Engine 156 P0-3b, a question gift: `want` empty) put to its listener: the
        listener's own decision, held for the day per exact terms, and its quote only on that yes."""
        occ = t["occasion"]
        if not occ or occ.get("event") != sid:
            return self._tw_unheld(a, t, "busy", sid, rid)
        if self._asking(t, a["id"]):
            q = next((x for x in self.state["player"].get("asks", []) if x["asker"] == t["id"]), None)
            if q is not None and q["action"] in ("trade", SELL_TO, DEAL_QUOTE):
                self._settle_ask(q, 0, [rid])
            else:
                return self._tw_unheld(a, t, "busy", sid, rid)
        key = canonical({"g": give, "w": want})
        why = self._offer_limit(a, t, give, want, dialogue=True)
        book = self._offer_book(t, a["id"])
        held = book.get(key)
        occ["interpret"] = rid
        if why is not None:
            occ["dialogue_deal"] = {"gives": give, "gets": want, "key": key, "interpret": rid,
                                    "answer": "no", "decided": None, "withheld": why}
            return
        if held is not None and held.get("done") and self._worth(want) > self._worth(give):
            occ["dialogue_deal"] = {"gives": give, "gets": want, "key": key, "interpret": rid,
                                    "answer": "no", "decided": None, "withheld": "already traded"}
            return
        if held is not None:
            occ["dialogue_deal"] = {"gives": give, "gets": want, "key": key, "interpret": rid,
                                    "answer": held["answer"], "decided": held["event"]}
            return
        if len(book) >= OFFERS_PER_DAY:
            occ["dialogue_deal"] = {"gives": give, "gets": want, "key": key, "interpret": rid,
                                    "answer": "no", "decided": None, "withheld": "too many offers"}
            return
        p = self._talk_params()
        facts = [int(a["inv"]["food"] > 0), int(a["needs"]["hunger"] >= p["hungry_at"])]
        data = {"with": a["id"], "move": DEAL_MOVE, "gives": give, "gets": want,
                **({"think": p["think"]} if p["think"] and p["consent"] == "private" else {})}
        self._hold_offer(t, a["id"], key, None, None)
        occ["dialogue_deal"] = {"gives": give, "gets": want, "key": key, "interpret": rid,
                                "answer": None, "decided": None}
        filed = self._act_decide(t, a, act, [sid, rid], data, facts,
                                 lambda did, out: self._dialogue_deal_decided(t, a["id"], key, did, out),
                                 LINE_ATTEMPTS)
        assert filed, "one line lands on a listener per tick"

    def _interp_act(self, a: dict, t: dict, rid: int, sid: int, sale: bool):
        """An immediate act has one path. A request outside the supported terms never shrinks to one food."""
        event, occ = self.events[rid], t["occasion"]
        act = event.data["act"]
        gift = typed_gift(event)
        if gift and self._typed_key("hands"):
            what, count = gift
            if what in event.data.get("tapped", ()):
                return
            if (asked := self._question_gift(a, t, sid, act)) is not None:  # Engine 156 (P0-3b): waits for a yes
                return self._interp_deal(a, t, rid, sid, act, *asked)
            if what in GIVES:
                return self._typed_give(a, t, rid, sid, what, count)
            if what in self._counts():
                return self._typed_give_good(a, t, rid, sid, what, count)
            return self._tw_unheld(a, t, "request", sid, rid)
        if act.get("act") in DEAL_ACTS and act != acts.from_move(BUY_MOVE, self._price()):
            sides = acts.deal_sides(act)
            counts = set(self._counts())
            if sides is None or not (set(sides[0]) <= counts and set(sides[1]) <= counts):
                return self._tw_unheld(a, t, "request", sid, rid)
            return self._interp_deal(a, t, rid, sid, act, *sides)
        buy = act.get("act") == "offers_buy"
        move, price = (BUY_MOVE, self._price()) if buy else (TYPED_MOVE, None)
        expected = acts.from_move(move, price)
        if self._declaring() and not buy and not sale:
            n = act.get("count", "")
            if n.isdigit() and 1 <= int(n) <= min(3, self._contract_params()["max_food"]):
                expected = {**expected, "count": n}
        if act != expected:
            if (self._declaring() and act.get("act") == "asks" and act.get("by") == "listener"
                    and act.get("when") == "now" and not a["asleep"] and self._owes(t, a["id"])):
                owed = self._settle_what(t, a["id"])
                if owed and act.get("what") in owed and self._has(t, owed):
                    if not occ or occ.get("event") != sid or self._asking(t, a["id"]):
                        return self._tw_unheld(a, t, "busy", sid, rid)
                    occ["settle_ask"] = rid
                    return
            return self._tw_unheld(a, t, "request", sid, rid)
        if not occ or occ.get("event") != sid:
            return self._tw_unheld(a, t, "busy", sid, rid)
        if self._asking(t, a["id"]):
            q = next((x for x in self.state["player"].get("asks", []) if x["asker"] == t["id"]), None)
            if buy and q is not None and q["action"] in ("trade", SELL_TO, DEAL_QUOTE):
                self._settle_ask(q, 0, [rid])
            else:
                return self._tw_unheld(a, t, "busy", sid, rid)
        occ.update(move=move, interpret=rid)
        if buy:
            occ["price"] = price
        self._talk_decide(t, a, sid, move, price, reading=rid)
