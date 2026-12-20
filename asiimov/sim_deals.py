"""deal-1 (B5): the player's keyed offer, how a villager weighs it, and how it settles.

A part of Sim (asiimov/sim.py). The words of an offer's two sides are shared (sim_base.py: offer_side); the wording
of the prompt's tail is sim.py's. The methods were moved here whole from sim.py on 2026-12-03; the log and every
prompt are byte for byte what they were.
"""
import json

from . import acts as act_rec
from .events import canonical
from .things import THINGS
from .verbs import DELIBERATE_ACTIONS, GIFTS
from .worldmap import REACH
from .sim_base import (
    LISTEN_TICKS, OFFER_COUNTS, SHARE_BASE, SHARE_KIN, SHARE_MAX, SICK_ACTIONS, TICKS_PER_DAY, _clamp, offer_empty,
    offer_side,
)

OFFERS_PER_DAY = 3     # distinct decided offers one giver may put to one receiver in a day (B5.7)
# acts (Phase 4 step 2): the keys of the decisions keyed offers put to one receiver in a tick (minds.mind_key), beside
# a line's (Talk's LINE_ATTEMPTS): as many as the distinct offers one giver may put to it in a day
OFFER_ATTEMPTS = tuple(range(17, 17 + OFFERS_PER_DAY))
OFFER_KEEP_FOOD = 1    # food the receiver keeps after any trade that takes food from it
OFFER_MIN_AFFINITY = -300  # a grudge below this takes no offer
OFFER_WARMS = 50       # a yes warms the one who offered to the one who took it, as a yes to an ask does
OFFER_GIFT_SETTLES = True


def offer_said(give: dict, want: dict) -> str:
    """The offer as the one who makes it would say it: the engine's words, kept as the occasion's detail."""
    return (f"I ask you for {offer_side(want, yours=True)}." if offer_empty(give)
            else f"I offer you {offer_side(give)} for {offer_side(want, yours=True)}.")


class Deals:
    # ------------------------------------------------------------------ what a deliberation is offered
    def _offer(self, a: dict, view: dict) -> list[str]:
        """The actions a deliberation offers: those that can work now, by what the agent knows (T16f's F1).
        buy_food only at the market with enough coin and food on show; go_market not without enough coin,
        nor when today's belief or the stall in front of you says it is empty; buy_from only with the coin.
        The situation says why each is withheld: NO_COIN_LINE, the belief line, the market's shown stock,
        or "sold only at the market"."""
        if "sick" in self.state and (view.get("occasion") or {}).get("why") == "sick":
            return list(SICK_ACTIONS)  # sick-1: a sick ask offers work or home, nothing else (a read: no state)
        coin_ok = a["inv"]["coin"] >= self._price()
        shown = view.get("market_food")
        drop = set()
        if not (view["at_market"] and coin_ok and shown):
            drop.add("buy_food")
        if not coin_ok or self._market_belief(a) or shown == 0:
            drop.add("go_market")
        if not coin_ok:
            drop.add("buy_from")
        # A person action with nobody it may name is not offered either, so the prompt, the reply schema
        # (llm.PERSON_ACTIONS) and `withheld` agree (PR #22 review: 7.6% of famine deliberations).
        if not view["present"]:
            drop |= {"ask_food", "buy_from", "steal"}
        if not any(p["kin"] for p in view["present"]):  # family here (the map's place check)
            drop.add("ask_kin")
        if "people" in view and not view["people"]:  # set by _situation; _request checks the offer again after it
            drop |= {"give_food", "give_coin", "seek", "avoid"}
        if (view.get("occasion") or {}).get("why") == "spoken":  # say-1: talk moves no goods (Steering 06:45Z)
            drop |= set(GIFTS)
        return [x for x in DELIBERATE_ACTIONS if x not in drop]

    def _do_offer(self, a: dict, eid: int, action: str, target):
        return self._offer_act(a, eid, target)

    # ------------------------------------------------------------------ deal-1 (B5): the offer
    def _counts(self) -> tuple:
        """The counted parts a side of an offer may name in this world: food and coin, and with goods (economy-1
        step 2) each of the world's goods, in the stake's order."""
        g = self._goods()
        return (*OFFER_COUNTS, *g["items"]) if g else OFFER_COUNTS

    def _side_words(self, side: dict) -> dict:
        """A side with its things as their kinds, sorted: the form its words and a held decision take."""
        kinds = sorted(self.thing(i)["kind"] for i in side.get("things", ()))
        return {**{k: side[k] for k in self._counts() if k in side}, **({"things": kinds} if kinds else {})}

    def _worth(self, words: dict) -> int:
        """What a side is worth in coin when an offer is weighed: food at the stall's price, a coin 1, a thing
        its kind's worth (things.THINGS), a good its price (economy-1; the stall's, where there is a goods stall)."""
        goods = (self._goods() or {}).get("items", {})
        return (words.get("food", 0) * self._price() + words.get("coin", 0)
                + sum(THINGS[k]["worth"] for k in words.get("things", ()))
                + sum(words.get(g, 0) * self._good_price(g) for g in goods))

    def _gift_warmth(self, worth: int) -> int:
        """How much a gift worth `worth` coin warms its receiver to the giver: one rule for every gift (Steering
        2026-11-25 04:38Z). A meal's price or more is 100, which is what give_food (1 food) and give_coin (a meal's
        price) give; under it, in proportion, so a picked flower or a single coin doesn't buy a meal's warmth."""
        price = self._price()
        return 100 * min(worth, price) // price

    def _holds(self, x: dict, side: dict) -> bool:
        """Whether `x` holds everything a side names: the counts, and each thing in its own hands."""
        for i in side.get("things", ()):
            r = self.thing(i)
            if r is None or r["holder"] != x["id"]:
                return False
        return all(x["inv"][k] >= side.get(k, 0) for k in self._counts())

    def _offer_limit(self, a: dict, t: dict, give: dict, want: dict, *, dialogue: bool = False) -> str | None:
        """Why `a`'s offer of `give` for `want` can't be put to `t`, or settled with it, as things stand (B5.7):
        the receipt's reason, or None. Out of reach, asleep, the giver lacks what it offers, the receiver lacks
        what is wanted, the receiver would keep under OFFER_KEEP_FOOD food, a grudge below OFFER_MIN_AFFINITY, or
        hands that would be over-full. A gift (nothing wanted) is held to reach, sleep, holdings and hands only.
        economy-1, in a trade of goods: the receiver keeps what it sells no one (_sellable: one unit of a good its
        own trade uses), "nothing to spare"; and it takes in trade only a good its trade uses, "no use for it" (a
        gift of any good is taken).
        Read-only. Checked when the offer lands, when its answer is asked for, and after the answer's words."""
        if not self._near(a, t):
            return "target not here"
        if t["asleep"]:
            return "target asleep"
        if not self._holds(a, give):
            return "not yours to offer"
        if not self._holds(t, want):
            return "not theirs to give"
        if not offer_empty(want):
            if want.get("food") and t["inv"]["food"] - want["food"] + give.get("food", 0) < OFFER_KEEP_FOOD:
                return "nothing to spare"
            if t["relationships"].get(str(a["id"]), {}).get("affinity", 0) < OFFER_MIN_AFFINITY:
                return "bad terms"
            for g, row in (self._goods() or {}).get("items", {}).items():
                if want.get(g, 0) > self._sellable(t, g) + give.get(g, 0):
                    return "nothing to spare"
                if (give.get(g, 0) > want.get(g, 0) and t["role"] not in row["users"]
                        and not (dialogue and t["role"] == "trader")):
                    return "no use for it"
        cap = self.state.get("stakes", {}).get("things", {}).get("carry", 0)
        more = len(give.get("things", ())) - len(want.get("things", ()))  # things the receiver ends up with, net
        if more > 0 and len(self.carried(t["id"])) + more > cap:
            return "target hands full"
        if more < 0 and len(self.carried(a["id"])) - more > cap:
            return "hands full"
        return None

    def _offer_roll_limit(self, t: dict, a: dict, give: dict, want: dict, later: dict | None = None) -> tuple[int, dict]:
        """Under what roll (of 1000) `t`'s nature takes `a`'s offer of `give` for `want` (sides in words), and what
        that rests on. Each side is worth its coin (_worth): v_in comes to `t`, v_out leaves it. The terms run from
        ask_food's base (nothing for something) through buy_from's (an even trade: 1 food at the stall's price is
        exactly buy_from) up to SHARE_MAX (something for nothing). To the terms go the same agreeableness, affinity
        and kin as _share_answer adds, clamped as there; a bare ask of family is ask_kin's rule, as ask_food's is.
        The loss cap (Steering 2026-11-25 04:06Z): where `t` would be out more than one food's price, the limit
        falls by price / loss, so the odds of a yes shrink as fast as the stake grows ("1 coin for 50 coin" would
        else stand at the bare ask's odds). 1 food for its price, and a bare ask for 1 food, lose no more than that
        price, so both keep the odds of the acts they settle like."""
        price = self._price()
        v_in, v_out = self._worth(give), self._worth(want)
        credit, vouch = None, {}
        if later is not None:  # contract-1: what `t` would owe counts in full, what `a` promises at `t`'s credit for it
            credit = self._credit(t, a)
            vouch = {"vouch": 1} if self._vouched(t, a["id"]) else {}  # Engine 157 K2: the credit was vouched up
            v_in, v_out = v_in + self._worth(later["give"]) * credit // 100, v_out + self._worth(later["want"])
        low, fair = SHARE_BASE["ask_food"], SHARE_BASE["buy_from"]
        if v_in < v_out:
            terms = low + (fair - low) * v_in // v_out
        elif v_in == v_out:
            terms = fair
        else:
            terms = fair + (SHARE_MAX - fair) * (v_in - v_out) // v_in
        kin = a["id"] in self.state["families"][t["family"]]["members"]
        if offer_empty(give) and kin and later is None:
            limit = self._kin_limit(t, a)
        else:
            affinity = t["relationships"].get(str(a["id"]), {}).get("affinity", 0)
            limit = _clamp(terms + t["traits"]["agreeableness"] // 4 + affinity // 4 + (SHARE_KIN if kin else 0),
                           0, SHARE_MAX)
        loss = max(v_out - v_in, 0)
        if loss > price:
            limit = limit * price // loss
        return limit, {"terms": terms, "in": v_in, "out": v_out, "loss": loss, "kin": kin,
                       **({} if credit is None else {"credit": credit}), **vouch}

    def _offer_book(self, t: dict, giver: int) -> dict:
        """The answers `t` holds today to `giver`'s offers, by exact terms: {key: {"answer", "event", "done"}},
        `done` once a yes was dealt. The live record, or an empty one."""
        b = t.get("offers", {}).get(str(giver))
        return b["held"] if b is not None and b["day"] == self.state["tick"] // TICKS_PER_DAY else {}

    def _hold_offer(self, t: dict, giver: int, key: str, answer: str, eid: int):
        """Store `t`'s answer to these exact terms for the day, made by event `eid`. Only today's are kept: a world
        with no player never has the field."""
        day = self.state["tick"] // TICKS_PER_DAY
        book = {k: v for k, v in t.get("offers", {}).items() if v["day"] == day}
        book.setdefault(str(giver), {"day": day, "held": {}})["held"][key] = {"answer": answer, "event": eid, "done": 0}
        t["offers"] = book

    def _move(self, frm: dict, to: dict, side: dict):
        """Hand a side over: its counts, and each thing into `to`'s hands."""
        for k in self._counts():
            frm["inv"][k] -= side.get(k, 0)
            to["inv"][k] += side.get(k, 0)
        for i in side.get("things", ()):
            self.thing(i)["holder"] = to["id"]

    def _offer_act(self, a: dict, eid: int, target):
        """deal-1: the player's offer to a villager in reach lands. A limit refuses it with its reason: no roll, no
        call. A gift moves at once, as give_food's does. Anything else is put to the villager: an `offered` event
        in a line's place, the listening hold, and the villager's nature answers it, once for the day per exact
        terms (a `decided` roll on its own keyed stream, which a second offer of the same terms finds held, and at
        most OFFERS_PER_DAY distinct terms a day; terms it loses on and already dealt on are done for the day). The villager then
        speaks that answer (its "spoken" occasion carries the offer), and a yes settles after its words."""
        agents, tick = self.state["agents"], self.state["tick"]
        d = json.loads(json.dumps(self.events[eid].data))  # a copy: the sides go into state
        give, want, later = d["give"], d["want"], d.get("later")
        if not (0 <= target < len(agents)) or target == a["id"]:
            return self._receipt(a, eid, "offer", False, "unknown target")
        t, to = agents[target], {"to": target}
        why = self._offer_limit(a, t, give, want)
        if why is None and later is not None:  # contract-1: what a promise in it adds to the limits
            why = self._later_limit(a, t, later, landing=True)
        if why is not None:
            return self._receipt(a, eid, "offer", False, why, extra=to)
        gw, ww = self._side_words(give), self._side_words(want)
        if offer_empty(want) and later is None:
            return self._offer_gift(a, t, eid, give, gw)
        lt = {} if later is None else {"later": later}  # carried only by an offer that promises: any other is deal-1's
        key, book = canonical({"give": gw, "want": ww, **lt}), self._offer_book(t, a["id"])
        held = book.get(key)
        # Terms the receiver loses on, once dealt, are done for the day; a fair or better deal's held yes may be
        # had again, within the limits (Steering 2026-11-25 04:35Z: a fair repeat is no pump, a lossy one is).
        if held is not None and held["done"] and self._worth(ww) > self._worth(gw):
            return self._receipt(a, eid, "offer", False, "already traded", extra=to)
        if held is None and len(book) >= OFFERS_PER_DAY:
            return self._receipt(a, eid, "offer", False, "too many offers", extra=to)
        oid = self._emit("offered", "rule", a["id"], {"with": target, "gives": give, "gets": want, "place": a["place"],
                                                      **lt}, [eid])
        priced = give.get("food") or want.get("food")  # food is weighed at the stall's price
        priced = priced or later is not None and (later["give"].get("food") or later["want"].get("food"))
        rec = act_rec.from_offer(gw, ww, later) if held is None and self._talk_params()["acts"] else None
        if rec is not None and self._act_decide(
                t, a, rec, [oid] + (self._price_cause() if priced else []),
                {"with": a["id"], "move": "offer", "gives": gw, "gets": ww},
                [int(a["inv"]["food"] > 0), int(a["needs"]["hunger"] >= self._talk_params()["hungry_at"])],
                lambda did, out: self._offer_decided(t, a["id"], key, did, out), OFFER_ATTEMPTS):
            # acts (Phase 4 step 2): its mind decides these terms in this tick's commit, from the act's record; held
            # undecided until then, so the same terms again find them held, and answered the tick after (Sim's
            # _maybe_deliberate), as a line is. Past OFFER_ATTEMPTS in one tick (a body changed hands in it), or
            # terms the record can't hold, its nature answers as before
            self._hold_offer(t, a["id"], key, None, None)
            held = self._offer_book(t, a["id"])[key]
        if held is None:  # its nature answers these terms once today, on a stream of their own (T22)
            day = tick // TICKS_PER_DAY
            stream = f"offer:{target}:{a['id']}:{key}"
            roll = self.rng.at(stream, day, 0, 999)
            limit, basis = self._offer_roll_limit(t, a, gw, ww, later) if later is not None \
                else self._offer_roll_limit(t, a, gw, ww)
            answer = "yes" if roll < limit else "no"
            did = self._emit("decided", "chance", target,
                             {"with": a["id"], "move": "offer", "gives": gw, "gets": ww, **lt, "answer": answer,
                              "stream": stream, "index": day, "roll": roll, "limit": limit, **basis},
                             [oid] + (self._price_cause() if priced else []))
            self._hold_offer(t, a["id"], key, answer, did)
            held = self._offer_book(t, a["id"])[key]
        self._met(a, target)
        self._met(t, a["id"])
        ask = offer_empty(give)
        if later is not None:
            g, w = self._terms(gw, ww, later, False)  # worded as the prompt words it: an ask, a promise or an offer
            self._note(target, f"{a['name']} asked me for {w}" if not g else f"{a['name']} promised me {g}" if not w
                       else f"{a['name']} offered me {g} for {w}")
            self._note(a["id"], f"I asked {t['name']} for {w}" if not g else f"I promised {t['name']} {g}" if not w
                       else f"I offered {t['name']} {g} for {w}")
        else:
            self._note(target, f"{a['name']} asked me for {offer_side(ww)}" if ask
                       else f"{a['name']} offered me {offer_side(gw)} for {offer_side(ww)}")
            self._note(a["id"], f"I asked {t['name']} for {offer_side(ww)}" if ask
                       else f"I offered {t['name']} {offer_side(gw)} for {offer_side(ww)}")
        self._listen(t, oid)
        # Always heard, as a line is: it replaces any pending occasion. Its detail is the engine's own sentence.
        t["occasion"] = {"why": "spoken", "salience": t["cognition"]["deliberation_threshold"], "who": a["id"],
                         "event": oid, "detail": offer_said(gw, ww) if later is None else self._promise_said(gw, ww, later),
                         "tick": tick,
                         "offer": {"gives": give, "gets": want, "words": [gw, ww], "key": key,
                                   "answer": held["answer"], "decided": held["event"], **lt}}
        return self._receipt(a, eid, "offer", True, "offered", extra=to, parents=[oid])

    def _offer_decided(self, t: dict, giver: int, key: str, did: int, out: dict | None):
        """acts: `t`'s mind has decided `giver`'s terms `key` (its `mind_decide`, `did`); anything but a parsed yes is
        a no (text-1 spec §3.2). Held for the day as a roll's answer is, and given to the offer `t` is to answer, where
        its occasion still holds these terms undecided."""
        answer = "yes" if (out or {}).get("answer") == "yes" else "no"
        self._hold_offer(t, giver, key, answer, did)
        occ = t["occasion"]
        off = (occ or {}).get("offer")
        if off is not None and occ["who"] == giver and off["key"] == key and off["decided"] is None:
            off["answer"], off["decided"] = answer, did

    def _dialogue_deal_decided(self, t: dict, giver: int, key: str, did: int, out: dict | None):
        """acts: `t`'s mind has decided `giver`'s dialogue deal terms `key`; held for the day as an offer is."""
        answer = "yes" if (out or {}).get("answer") == "yes" else "no"
        self._hold_offer(t, giver, key, answer, did)
        occ = t["occasion"]
        dd = (occ or {}).get("dialogue_deal")
        if dd is not None and occ["who"] == giver and dd["key"] == key and dd["decided"] is None:
            dd["answer"], dd["decided"] = answer, did

    def _offer_gift(self, a: dict, t: dict, eid: int, give: dict, gw: dict):
        """An offer that wants nothing first settles a matching debt. Any gift moves at once with a `deal`, and the receiver
        warms to the giver and may stop to think. The warmth is give_food's 100 for a gift worth a meal's price or
        more, and in proportion under it (Steering 2026-11-25 04:35Z), so a coin doesn't buy what a meal buys; the
        receipt cites the price step in force, as give_coin's does."""
        if OFFER_GIFT_SETTLES and give and not give.get("things"):
            first = self._settle_what(a, t["id"])
            if first == give:
                return self._settle_act(a, eid, t["id"])
            if first is not None:
                rid = self._settle_act(a, eid, t["id"], give=give)
                if rid is not None:
                    return rid
        did = self._gift_deal(a, t, give, [eid])
        rid = self._receipt(a, eid, "offer", True, "gave", extra={"to": t["id"]}, parents=[did] + self._price_cause())
        goods = (self._goods() or {}).get("items", {})
        if give.get("food", 0) > 0 or any(give.get(g, 0) > 0 for g, row in goods.items() if row["use"] == "sick"):
            self._aid(t, a["id"], rid)  # Engine 157 K2: food or a remedy to one in need moves its trust (standing only)
        self._gift_received(a, t, gw, rid)
        self._close_contact(a, t, rid)
        self._keep(a, t, eid)
        return rid

    def _gift_deal(self, a: dict, t: dict, give: dict, parents: list) -> int:
        """Only the gift portion moves here. A surplus cites the word the rest of the handover settled."""
        did = self._emit("deal", "rule", a["id"], {"move": "offer", "from": a["id"], "to": t["id"], "gives": give,
                                                   "gets": {}, "ok": True}, parents)
        self._move(a, t, give)
        return did

    def _gift_received(self, a: dict, t: dict, gw: dict, rid: int):
        words = offer_side(gw)
        rel = self._met(t, a["id"])
        rel["affinity"] = min(1000, rel["affinity"] + self._gift_warmth(self._worth(gw)))
        rel["cause"] = rid
        self._met(a, t["id"])
        self._note(a["id"], f"gave {words} to {t['name']}")
        self._note(t["id"], f"{a['name']} gave me {words}")
        self._claim(t, a, "gave", rid, words)
        self._occasion(t, "gift", 400 + t["traits"]["agreeableness"] // 4, a["id"], rid, words)

    def _offer_gone(self, t: dict, occ: dict):
        """deal-1 (Steering 2026-11-25 04:50Z): the one who made the offer is out of reach when `t` would answer it.
        A villager doesn't speak to someone who has left: no answer call, and a `deal` that moved nothing says
        "gone", citing the offer and `t`'s decision, so the player is told. Its terms stay open for the day."""
        sp, off = self.state["agents"][occ["who"]], occ["offer"]
        self._note(sp["id"], f"I left before {t['name']} answered my offer")
        did = self._emit("deal", "rule", sp["id"], {"move": "offer", "from": sp["id"], "to": t["id"],
                                                   "gives": off["gives"], "gets": off["gets"], "ok": False, "why": "gone"},
                         [occ["event"], off["decided"]])
        self._offer_claim(t, sp, off, "gone", did)

    def _settle_offer(self, t: dict, occ: dict, eid: int, withheld: str | None):
        """After the answer's words (B5.2b). A rolled no is the villager's no: its words say it, and no deal is
        written. A yes is checked again, live, and moves both sides at once in one `deal` that cites the offer, the
        answer and the decision. hold-2: any answer spoken once the offerer (a player's body) is out of reach ends
        "gone" first, whatever it was. A yes that can no longer be had (`withheld`: found when the answer's prompt was
        built; or found here) writes a deal that moved nothing, with its reason, so a yes never just fizzles."""
        sp, off = self.state["agents"][occ["who"]], occ["offer"]
        give, want = off["gives"], off["gets"]
        gw, ww = off["words"]
        ask = offer_empty(gw)
        r = self._met(sp, t["id"])
        self._met(t, sp["id"])
        if self._apart(t, sp):
            # hold-2 (Steering 2026-12-02 14:26Z, 14:34Z): whatever is spoken once the offerer is out of reach, a
            # yes, a no or a yes that can't be had, reads to it the same, and as _offer_gone: the note and a deal
            # that moved nothing, "gone". Checked before the answer and before `withheld`, or which line followed a
            # walk-away (a reason, "gone", or none) would give away the answer it never heard. A no stays the day's
            # answer to these terms
            self._note(sp["id"], f"I left before {t['name']} answered my offer")
            did = self._emit("deal", "rule", sp["id"], {"move": "offer", "from": sp["id"], "to": t["id"], "gives": give,
                                                       "gets": want, "ok": False, "why": "gone"},
                             [occ["event"], eid, off["decided"]])
            self._offer_claim(t, sp, off, "gone", did)
            return
        if off["answer"] != "yes":
            self._note(sp["id"], f"{t['name']} turned down what I offered" if off.get("later")  # contract-1
                       else f"{t['name']} refused to give me {offer_side(ww)}" if ask
                       else f"{t['name']} turned down my offer of {offer_side(gw)} for {offer_side(ww)}")
            self._offer_claim(t, sp, off, "no", eid)
            return
        why = withheld if withheld is not None else self._offer_limit(sp, t, give, want)
        if why is None and off.get("later"):
            why = self._later_limit(sp, t, off["later"])
        why = "gone" if why == "target not here" else why  # said from the offerer's side, as _offer_gone's
        data = {"move": "offer", "from": sp["id"], "to": t["id"], "gives": give, "gets": want}
        parents = [occ["event"], eid, off["decided"]]
        if why is not None:
            if why == "gone":  # hold-2: the same note as an answer nobody heard, and as _offer_gone's (an offerer who is no player's body)
                self._note(sp["id"], f"I left before {t['name']} answered my offer")
            did = self._emit("deal", "rule", sp["id"], {**data, "ok": False, "why": why}, parents)
            if why == "gone":
                self._offer_claim(t, sp, off, "gone", did)
            return
        self._move(sp, t, give)
        self._move(t, sp, want)
        held = self._offer_book(t, sp["id"]).get(off["key"])
        if held is not None and held["event"] == off["decided"]:
            held["done"] = 1  # these terms are dealt for today
        r["affinity"] = min(1000, r["affinity"] + OFFER_WARMS)
        if off.get("later"):  # contract-1: the now sides have moved; what is promised becomes a record the world holds
            did = self._emit("deal", "rule", sp["id"], {**data, "ok": True}, parents)
            self._note_remedy_deal(self.events[did])
            self._contract_open(sp, t, off, parents, did)
            return self._offer_claim(t, sp, off, "yes", did)
        if ask:
            self._note(sp["id"], f"{t['name']} gave me {offer_side(ww)} when I asked")
            self._note(t["id"], f"gave {offer_side(ww)} to {sp['name']}, who asked")
        else:
            self._note(sp["id"], f"traded with {t['name']}: gave {offer_side(gw)}, got {offer_side(ww)}")
            self._note(t["id"], f"traded with {sp['name']}: gave {offer_side(ww)}, got {offer_side(gw)}")
        did = self._emit("deal", "rule", sp["id"], {**data, "ok": True}, parents)
        self._note_remedy_deal(self.events[did])
        self._offer_claim(t, sp, off, "yes", did)

    def _keep(self, a: dict, b: dict, eid: int):
        """reach-1 (Steering 2026-11-23 20:24Z): an act of the player's on a walker it stopped, from within
        reach, keeps that walker standing for LISTEN_TICKS from now, as a line does. Nothing for anyone else."""
        if not self._halted(b) or not self._within(a, b, REACH):
            return
        self._halt(b, LISTEN_TICKS, [eid])
        ov = b["override"]
        if ov is not None and ov.get("talk") and ov["do"] == "stay":
            self._agenda_refresh(b, max(ov["left"], LISTEN_TICKS))
