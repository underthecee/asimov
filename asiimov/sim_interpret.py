"""interpret, step 1 (plan/interpret-design.md; Steering 2026-12-11 06:22Z, point 2): the shadow reading. Behind the
talk stake's key `interpret` (off by default, outside --sandbox), every line the player's body says to a villager, and
every villager's reply to that body, is read by asiimov.interpret's one reading: filed as the line is said, sent at the
next commit off the critical path (no reply waits on it), and landed two ticks on as a `mind_interpret` event that
moves nothing. A reading not back by then lands as `late`, so it never holds a tick (but with two-way's key the reading
of a player's line, which books, waits for its reply); the log keeps what happened, and a replay serves it from the
record, byte for byte. With sayback, the player's line is read in the same commit. With acts as well,
that single reading supplies any private decision or immediate gift. A standing ask takes only a yes/no.
The rows these readings make are tuning data only, never blind rows
(L62). A world without the key never runs a line of this, and its state and log are as before."""
import json
from dataclasses import asdict

from . import acts
from .claims import day_name
from .events import canonical
from .interpret import (EARLIER, GOODS, INTERPRET_LINE, INTERPRET_REPLY, NO_PLACE, OFF_LIST, PLACE_WORDS, home,
                        interpret_prompt, interpret_read, places, standing_words)
from .memory import prompt_hash, tokens
from .minds import MindReply, MindRequest, ReplayDivergence
from .sim_base import TICKS_PER_DAY
from .sim_talk import BUY_MOVE, TYPED_MOVE, buy_words
from .sim_typed import YESNO_ASKS, typed_gift

LAND_TICKS = 2  # a shadow reading lands this many ticks after its line: time enough to come back off the path
ASK_FOOD = ("ask_food", "ask_kin")  # a villager's standing ask of the body for food, as the reading's rows hold one;
# the others (a wish to buy food, trade-1's supply buy) are said in the words the yes/no reading has for them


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

    def _interp_standing(self, speaker: dict, listener: dict) -> list[str]:
        """What stands between the two as the line is said, in the engine's words (interpret.standing_words): an ask
        or a quote of the villager's standing with the player's body, and every open clause between them."""
        p, items = self.state.get("player") or {}, []
        body, villager = (speaker, listener) if p.get("agent") == speaker["id"] else (listener, speaker)
        for q in p.get("asks", []):
            if q["asker"] != villager["id"]:
                continue
            side = "speaker" if q["asker"] == speaker["id"] else "listener"
            if q["action"] == "sell_to":  # the two-step buy: the villager's quote
                items.append({"kind": "quote", "by": side, "what": "food", "count": 1, "price": q["price"] - q.get("paid", 0)})
            elif q["action"] in ASK_FOOD:
                items.append({"kind": "ask", "by": side, "what": "food", "count": 1})
            elif q["action"] in YESNO_ASKS:
                items.append({"kind": "asked", "by": side, "words": YESNO_ASKS[q["action"]].format(
                    who=body["name"], price=self._price())})
        for rec in self._between(speaker["id"], listener["id"]) if self._contract_params() is not None else []:
            for c in rec["clauses"]:
                if c["state"] != "open":
                    continue
                side = "speaker" if c["by"] == speaker["id"] else "listener"
                slots = self._interp_slots(c.get("at") if c.get("tw") != "soon" else None,
                                           c["due"] if c["due"] is not None else self.state["tick"],
                                           c.get("place"), speaker, listener)
                if c.get("tw") in ("day", "soon"):  # two-way: a day's waking hours name no hour, and G2's window no day
                    slots["hour"] = "not said"
                    if c["tw"] == "soon":
                        slots["day"] = "not said"
                if c["kind"] == "come":
                    items.append({"kind": "promise", "by": side, "what": "visit", "count": 1, **slots})
                for g in GOODS:
                    if c["kind"] != "come" and c["what"].get(g):
                        items.append({"kind": "promise", "by": side, "what": g, "count": c["what"][g], **slots})
        return [self._interp_words(i, speaker["name"], listener["name"]) for i in items]

    @staticmethod
    def _interp_words(item: dict, speaker: str, listener: str) -> str:
        if item["kind"] == "asked":  # an ask the reading's rows don't hold, in the yes/no reading's words for it
            by, other = (speaker, listener) if item["by"] == "speaker" else (listener, speaker)
            return f"{by} asked {other} {item['words']}, and {other} hasn't answered."
        return standing_words(item, speaker, listener)

    def _interp_file(self, speaker: dict, listener: dict, eid: int, line: str, attempt: int, agent: int, tapped=None):
        """File the reading of `line` (event `eid`), said by `speaker` to `listener`: its prompt is built now, from
        the state the line was said in; it is sent at the next commit and lands LAND_TICKS on (_interp_fly)."""
        tick = self.state["tick"]
        names = {a["id"]: a["name"] for a in (speaker, listener)}
        before = [(names[who], words) for who, words in
                  self.state.get("interp_lines", {}).get(self._interp_pair(speaker, listener), [])]
        where = places(speaker["name"], listener["name"], {k for k in PLACE_WORDS if k in self.map["places"]})
        m = (tick % TICKS_PER_DAY) * 10
        now = f"{day_name(tick, TICKS_PER_DAY)}, {m // 60:02d}:{m % 60:02d}"
        wide = attempt == INTERPRET_LINE and self._talk_params()["sayback"]
        prompt = interpret_prompt(speaker["name"], listener["name"], line, before,
                                  self._interp_standing(speaker, listener), now, where, m // 60, legacy=not wide)
        view = {"interpret": {"line": eid, "speaker": speaker["id"], "listener": listener["id"], "where": where}}
        if wide:
            view["interpret"]["sayback"] = 1
            if tapped and self._talk_params()["acts"]:
                view["interpret"]["tapped"] = tapped
        req = MindRequest("interpret", agent, tick, prompt, prompt_hash(prompt), view, attempt=attempt)
        self._interp_said(speaker, listener, line)
        if wide:
            self._interp_now.append(req)  # same commit as hands, before the listener can answer
            return
        fields = {k: v for k, v in asdict(req).items() if k not in ("told", "owe", "hear", "buy") or v is not None}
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
        those due now as {line event: (request, reply)}. One not back by its due tick lands as `late` (no words), so
        a slow server never holds the tick; a replay serves each, `late` or not, from the record. two-way (check 1
        v4-7): with the key `twoway`, the reading of a player's line books what it reads, so it waits for its reply at
        its due tick, as G2's vow reading does: a slow server holds that tick rather than lose the player's word."""
        st, tick = self.state, self.state["tick"]
        filed = st.get("interpreting", {})
        for key in sorted((k for k in filed if int(k) not in self._ifut), key=int):
            self._ifut[int(key)] = self._send(MindRequest(**json.loads(filed[key]["req"])))
        due = {}
        for key in sorted((k for k, f in filed.items() if f["due"] <= tick), key=int):
            f, eid = filed.pop(key), int(key)
            req = MindRequest(**json.loads(f["req"]))
            fut = self._ifut.pop(eid)
            if self.expected is None and (fut.cancelled() or not fut.done()) \
                    and not (req.attempt == INTERPRET_LINE and self._twoway()):
                fut.cancel()
                due[eid] = (req, MindReply("", getattr(self.mind, "model", "unknown"), {"temperature": 0}, "late"))
                continue
            try:
                reply = fut.result()
            except ReplayDivergence:
                if self.expected is not None:
                    raise
                reply = self.mind.decide(req)  # filed in a resumed log's tail, recorded past it: asked live now
            due[eid] = (req, reply)
        if not st.get("interpreting", True):
            del st["interpreting"]
        return due

    def _interp_land(self, req: MindRequest, reply: MindReply, out):
        """A shadow reading lands: its mind event, citing the line it read, with what it read (empty where it was
        out of form, failed or late). It moves nothing, unless the key `twoway` is on: then a reading of a player's
        line books the player's own promise in it (TwoWay._tw_land)."""
        v = req.view["interpret"]
        failed = reply.finish_reason in ("error", "late") or (v.get("sayback") and reply.finish_reason == "length")
        read = None if failed else interpret_read(out, v["where"], legacy=not v.get("sayback"))
        data = {"kind": "interpret", "attempt": req.attempt, "line": v["line"], "speaker": v["speaker"],
                "listener": v["listener"], "filed": req.tick, "read": read or {}}
        p = self._talk_params()
        if v.get("sayback") and p["acts"]:
            a, t = (self.state["agents"][v[k]] for k in ("speaker", "listener"))
            price = self._price() if p["buy"] and buy_words(self.events[v["line"]].data["text"]) else None
            data["act"] = acts.from_interpret(read, a["name"], t["name"], self.map["places"], price=price) or {}
            if v.get("tapped"):
                data["tapped"] = v["tapped"]
        rid = self._emit_mind(req, reply, data, [v["line"]], tokens(req.prompt))
        if req.attempt == INTERPRET_LINE and self._twoway():
            self._tw_land(v, read, rid, req.tick)

    def _interp_act(self, a: dict, t: dict, rid: int, sid: int):
        """An immediate act has one path. A request outside the supported terms never shrinks to one food."""
        event, occ = self.events[rid], t["occasion"]
        act = event.data["act"]
        gift = typed_gift(event)
        if gift and self._typed_key("hands"):
            if gift[0] not in event.data.get("tapped", ()):
                self._typed_give(a, t, rid, sid, *gift)
            return
        buy = act.get("act") == "offers_buy"
        move, price = (BUY_MOVE, self._price()) if buy else (TYPED_MOVE, None)
        if act != acts.from_move(move, price):
            return self._tw_unheld(a, t, "request", sid, rid)
        if not occ or occ.get("event") != sid:
            return self._tw_unheld(a, t, "busy", sid, rid)
        occ.update(move=move, interpret=rid)
        if buy:
            occ["price"] = price
        self._talk_decide(t, a, sid, move, price, reading=rid)
