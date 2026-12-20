"""Sickness (B5 sick-1), the sick-neighbor channel (G3w-b) and the sick ask.

A part of Sim (asiimov/sim.py). The methods were moved here whole from sim.py on 2026-12-03; the log and every prompt
are byte for byte what they were.
"""
from collections import defaultdict

from .sim_base import DEFAULT_STEP_TICKS, SICK_ACTIONS, STEP_TICKS, TICKS_PER_DAY, WORKPLACE


class Sickness:
    # ------------------------------------------------------------------ sickness (B5 sick-1)
    def _make_sick(self, a: dict, parents: list, where: str | None = None, near: int | None = None) -> int | None:
        sk, aid = self.state["sick"], str(a["id"])
        if aid in sk["ill"] or aid in sk["immune"]:
            return None
        sk["ill"][aid] = self.state["tick"] + self.state["stakes"]["sick"]["days"] * TICKS_PER_DAY
        data = {"agent": a["id"]}
        if near is not None:
            data.update(place=where, near=near)
        eid = self._emit("sick", "chance", a["id"], data, parents)
        sk["src"][aid] = eid  # the cause whoever catches it from this agent cites
        # no IMPORTANT_WORDS key ("caught" weighs a theft's 8; L27)
        # a visit's contact can be out in the open (reach-1: two on open ground within a tile), with no place to name
        at = "out in the open" if where is None else f"at the {where.replace('_', ' ')}"
        self._note(a["id"], "fell sick" if near is None else f"fell sick {at} near {self.state['agents'][near]['name']}")
        return eid

    def _sickness(self):
        """The tick's start: recoveries, the 06:00 chance case and forced cases, then catching at shared places
        (each hour) and in homes (at midnight, sleepers included). Draws are keyed by (who, tick)."""
        sk, tick, ag, cfg = self.state["sick"], self.state["tick"], self.state["agents"], self.state["stakes"]["sick"]
        goods = self._goods()
        if goods:
            self._dose(goods)
        for aid in sorted(sk["ill"], key=int):
            if tick >= sk["ill"][aid]:
                del sk["ill"][aid]
                sk["immune"][aid] = tick
                sk.get("dosed", {}).pop(aid, None)
                self._note(int(aid), "got over the sickness")
                # supply-1: its input kept while it was sick and made no runs (economy-1: it kept its units)
                if "trade" in self.state.get("stakes", {}) and not goods:
                    rec = self.state["agents"][int(aid)]
                    rec["supplied"] = {n: tick // TICKS_PER_DAY for n in self._trade_needs(rec)}
                self._emit("recover", "rule", int(aid), {"agent": int(aid)}, [sk["src"][aid]])
        for t, who in cfg["cases"]:
            if t == tick:
                self._make_sick(ag[who], [])
        d = tick // TICKS_PER_DAY
        if tick % TICKS_PER_DAY == 36 and self.rng.at("sick-chance", d, 0, 999) < self._sick_chance(d, cfg):  # 06:00
            adults = [a for a in ag if a["role"] not in ("child", "elder")]
            self._make_sick(adults[self.rng.at("sick-pick", d, 0, len(adults) - 1)], [])
        if goods and tick % TICKS_PER_DAY == 36:
            self._shelf_dose(goods)  # Engine 158 (F-C): the village shelf's remedies (hearth only)
        midnight = tick % TICKS_PER_DAY == 0
        if tick % 6 or not sk["ill"]:
            return
        by_place = defaultdict(list)
        for a in ag:
            if a["place"] is not None and (not a["asleep"] or midnight):
                by_place[a["place"]].append(a)
        for place in sorted(by_place):
            here = by_place[place]
            home = place.startswith("home_")
            sick = [a for a in here if str(a["id"]) in sk["ill"]]
            if not sick or (home and not midnight):
                continue
            if not home:
                self._seen_sick(here, sick)
            p = cfg["catch_home_pm"] * self._cold_catch(place, d) if home else cfg["catch_work_pm"]
            src = min(a["id"] for a in sick)
            for b in here:
                if str(b["id"]) in sk["ill"] or str(b["id"]) in sk["immune"]:
                    continue
                if self.rng.at(f"catch:{b['id']}", tick, 0, 999) < p * len(sick):
                    self._make_sick(b, [sk["src"][str(src)]], place, src)

    def _sick_chance(self, day: int, cfg: dict) -> int:
        """The 06:00 chance case's per mille: the sick stake's, or on a winter day the hearth stake's `winter_pm` where
        it sets one (Engine 158, F-C: winter is the healer's season)."""
        h = self._hearth_stake()
        return h["winter_pm"] if h is not None and h["winter_pm"] and self._winter(day) else cfg["chance_pm"]

    def _cold_catch(self, place: str, day: int) -> int:
        """What a home's midnight catch is multiplied by: the hearth stake's `cold_home_pm` for the home of a family
        whose hearth went cold last night (Economy._hearth), else 1 (Engine 158, F-C: Wave D PC-6)."""
        h = self._hearth_stake()
        if h is None:
            return 1
        cold = self.state.get("hearth", {}).get("cold", {})
        f = next((fam["id"] for fam in self.state["families"] if fam["home"] == place), None)
        return h["cold_home_pm"] if f is not None and cold.get(str(f)) == day - 1 else 1

    def _shelf_dose(self, goods: dict):
        """Engine 158 (F-C, Wave D blueprint §3.3.4): at 06:00, after the household's doses (_dose) and the day's chance
        case, each sick villager in id order that isn't dosed and isn't held by a player, whose household (its members
        not held) holds no remedy and can't buy one (the goods stall has none, or it is short of the price and no
        household purse pays it: Economy._purse_of), takes a remedy from the village shelf while it holds one: a
        `store_out` (sick) to it, citing its sickness, then the dose (_take_dose), which cites that."""
        h, store = self._hearth_stake(), self.state.get("store", {})
        if h is None:
            return
        sk, ag = self.state["sick"], self.state["agents"]
        for aid in sorted(sk["ill"], key=int):
            if store.get("remedy", 0) < 1:
                return
            a = ag[int(aid)]
            if aid in sk.get("dosed", {}) or self._possessed(a):
                continue
            house = [m for m in self.state["families"][a["family"]]["members"] if not self._possessed(ag[m])]
            if any(ag[m]["inv"][g] > 0 for g, row in goods["items"].items() if row["use"] == "sick" for m in house):
                continue
            price = self._good_price("remedy")
            if self.state["goods_stall"]["remedy"]["stock"] > 0 and (
                    a["inv"]["coin"] >= price or self._purse_of(a, price) is not None):
                continue
            store["remedy"] -= 1
            a["inv"]["remedy"] += 1
            oid = self._emit("store_out", "rule", a["id"], {"remedy": 1, "why": "sick", "to": a["id"],
                                                           "store": store["remedy"]}, [sk["src"][aid]])
            self._take_dose(a, a, "remedy", [oid], note="took a remedy from the village shelf")

    def _dose(self, goods: dict):
        """economy-1: a sick villager takes a remedy (a good whose use is "sick") its household holds, its own first
        and then the lowest id's: once a sickness (`spent`, citing the sickness, `from` whoever of the household held
        it), and it is well `cure_days` sooner. Nothing a body a player holds has in hand is taken by this rule,
        whether a housemate is sick or the body itself is (its own remedy is the player's to use); a housemate's
        remedy is still given to a sick held body. And where the stake sets `immune_days`, a villager that long over
        a sickness can fall sick again."""
        sk, tick, ag = self.state["sick"], self.state["tick"], self.state["agents"]
        dosed = sk.setdefault("dosed", {})
        for aid in sorted(sk["ill"], key=int):
            a = ag[int(aid)]
            if aid in dosed:
                continue
            house = [m for m in [a["id"]] + [m for m in self.state["families"][a["family"]]["members"] if m != a["id"]]
                     if not self._possessed(ag[m])]
            got = next(((g, m) for g, row in goods["items"].items() if row["use"] == "sick"
                        for m in house if ag[m]["inv"][g] > 0), None)
            if got is None:
                continue
            self._take_dose(a, ag[got[1]], got[0])
        if goods["immune_days"]:
            for aid in sorted(sk["immune"], key=int):
                if tick - sk["immune"][aid] >= goods["immune_days"] * TICKS_PER_DAY:
                    del sk["immune"][aid]

    def _sick_days_left(self, aid: int) -> int:
        sk = self.state.get("sick")
        if not sk or str(aid) not in sk.get("ill", {}):
            return 0
        rem = sk["ill"][str(aid)] - self.state["tick"]
        return max(1, -(-rem // TICKS_PER_DAY)) if rem > 0 else 0

    def _holds_remedy(self, a: dict) -> bool:
        goods = self._goods()
        if not goods:
            return False
        return any(a["inv"].get(g, 0) > 0 for g, row in goods["items"].items() if row["use"] == "sick")

    def _sick_status(self, aid: int) -> str:
        sk = self.state.get("sick")
        if not sk or str(aid) not in sk.get("ill", {}):
            return ""
        if str(aid) in sk.get("dosed", {}):
            left = self._sick_days_left(aid)
            if left <= 0:
                return "already took a remedy, almost well"
            unit = "day" if left == 1 else "days"
            return f"already took a remedy, {left} {unit} left"
        if self._holds_remedy(self.state["agents"][aid]):
            return "already holds a remedy"
        return "still needs a remedy"

    def _dose_giver_note(self, a: dict) -> str:
        status = self._sick_status(a["id"])
        base = f"gave {a['name']} my remedy for the sickness"
        return f"{base} ({status})" if status else base

    def _note_dose_care(self, a: dict, m: dict, good: str):
        status = self._sick_status(a["id"])
        if not status:
            return
        self._note(a["id"], f"recovering from sickness ({status})")
        fam = self.state["families"][a["family"]]["members"]
        source = "a remedy" if m is a else f"{m['name']}'s remedy"
        for o in self.state["agents"]:
            if o["id"] in (a["id"], m["id"]):
                continue
            if o["id"] in fam:
                self._note(o["id"], f"{a['name']} took {source} ({status})")
            elif not o["asleep"] and self._near(a, o):
                self._note(o["id"], f"saw {a['name']} take {source} ({status})")

    def _take_dose(self, a: dict, m: dict, good: str, parents=(), note: str | None = None) -> int:
        """Sick `a` takes one `good` that `m` (itself, or one of its household) holds: the `spent`, the day sooner,
        and both remember it (`note`: what `a` remembers of it, where it isn't the household's or its own)."""
        sk, tick, aid = self.state["sick"], self.state["tick"], str(a["id"])
        m["inv"][good] -= 1
        sk.setdefault("dosed", {})[aid] = tick
        sk["ill"][aid] = max(tick, sk["ill"][aid] - self._goods()["cure_days"] * TICKS_PER_DAY)
        sid = self._emit("spent", "rule", a["id"],
                         {"goods": {good: 1}, "on": "sick", **({} if m is a else {"from": m["id"]})},
                         [sk["src"][aid]] + list(parents))
        self._note(a["id"], note or ("took a remedy for the sickness" if m is a
                                     else f"took a remedy {m['name']} had for the sickness"))
        if m is not a:
            self._note(m["id"], self._dose_giver_note(a))
        self._note_dose_care(a, m, good)
        return sid

    def _do_take_remedy(self, a: dict, eid: int, action: str, target):
        """economy-1 step 2: the player's sick body takes a remedy it holds, once a sickness, as a villager's is
        taken by rule (_dose leaves a held body's own remedy to the player)."""
        goods, sk, aid = self._goods(), self.state.get("sick"), str(a["id"])
        if not goods or sk is None:
            return self._receipt(a, eid, action, False, "not offered")
        if aid not in sk["ill"]:
            return self._receipt(a, eid, action, False, "not sick")
        if aid in sk.get("dosed", {}):
            return self._receipt(a, eid, action, False, "already taken")
        good = next((g for g, row in goods["items"].items() if row["use"] == "sick" and a["inv"][g] > 0), None)
        if good is None:
            return self._receipt(a, eid, action, False, "no remedy")
        sid = self._take_dose(a, a, good, [eid])
        return self._receipt(a, eid, action, True, "took remedy", parents=[sid])

    def _catch_in_talk(self, n0: int):
        sk, p = self.state["sick"], self.state["stakes"]["sick"]["catch_talk_pm"]
        for e in list(self.events[n0:]):
            if e.kind != "talk":
                continue
            for x, y in ((e.actor, e.data["with"]), (e.data["with"], e.actor)):
                if (str(x) in sk["ill"] and str(y) not in sk["ill"] and str(y) not in sk["immune"]
                        and self.rng.at(f"catch-talk:{y}", e.tick, 0, 999) < p):
                    self._make_sick(self.state["agents"][y], [e.id, sk["src"][str(x)]], e.data["place"], x)
            if "news" in sk:
                self._tell_sick(e)

    # ------------------------------------------------------------------ the sick-neighbor channel (G3w-b)
    def _knows(self, y: dict, x: dict) -> bool:
        """y knows x well enough to answer for them: a working adult outside x's family, awake, well, not a
        player's body, with affinity at least min_affinity toward x or contact in the last recent_days."""
        if (y["family"] == x["family"] or y["role"] in ("child", "elder") or y["asleep"] or self._possessed(y)
                or str(y["id"]) in self.state["sick"]["ill"]):
            return False
        cfg, r = self.state["stakes"]["neighbor"], y["relationships"].get(str(x["id"]))
        return r is not None and (r["affinity"] >= cfg["min_affinity"]
                                  or self.state["tick"] - r.get("last", -10 ** 9) <= cfg["recent_days"] * TICKS_PER_DAY)

    def _learn_sick_note(self, y: dict, x: dict, data: dict) -> str:
        if data["how"] == "seen":
            return f"saw that {x['name']} is sick"
        teller = self.state["agents"][data["by"]]
        base = f"heard from {teller['name']} that {x['name']} is sick"
        if self._goods() and teller["family"] == x["family"]:
            status = self._sick_status(x["id"])
            if status:
                return f"{base} ({status})"
        return base

    def _learn_sick(self, y: dict, x: dict, data: dict, parents: list):
        """y learns that x is sick (once per y and x): an event that cites how, a note, and the rule's answer."""
        news = self.state["sick"]["news"].setdefault(str(y["id"]), {})
        if str(x["id"]) in news or not self._knows(y, x):
            return
        eid = self._emit("sick_news", "rule", y["id"], {"about": x["id"], **data}, parents)
        news[str(x["id"])] = eid
        self._note(y["id"], self._learn_sick_note(y, x, data))
        self._neighbor_resolve(y, eid, x["id"])

    def _seen_sick(self, here: list, sick: list):
        """The hourly scan: everyone awake at a shared place that is not a home sees who there is sick."""
        for x in sick:
            for y in here:
                if y is not x and not y["asleep"]:
                    self._learn_sick(y, x, {"how": "seen", "place": x["place"]}, [self.state["sick"]["src"][str(x["id"])]])

    def _carried(self, z: dict) -> dict:
        """The sick villagers z can tell others about, with the event z's word cites: its family's sickness
        (the sick event) and anyone it visited or helped while they were sick (that visit or gift)."""
        sk, out = self.state["sick"], {}
        for m in self.state["families"][z["family"]]["members"]:
            if m != z["id"] and str(m) in sk["ill"]:
                out[m] = sk["src"][str(m)]
        for x, eid in sorted(sk["carry"].get(str(z["id"]), {}).items(), key=lambda kv: int(kv[0])):
            if x in sk["ill"]:
                out.setdefault(int(x), eid)
        return out

    def _tell_sick(self, e):
        """A chat: each side tells the other of the sickness it carries word of."""
        ag = self.state["agents"]
        for z, y in ((e.actor, e.data["with"]), (e.data["with"], e.actor)):
            for x, cause in sorted(self._carried(ag[z]).items()):
                if x != y:
                    self._learn_sick(ag[y], ag[x], {"how": "told", "by": z}, [e.id, cause])

    def _neighbor_gift(self, y: dict) -> str | None:
        return "food" if y["inv"]["food"] >= 1 else "coin" if y["inv"]["coin"] >= self._gift_coin() else None

    def _neighbor_pick(self, y: dict) -> str:
        """The trait rule (neighbor-1's stub rule, fixed before its pilot): the agreeable help if they have something
        to take, else the anxious keep away, else the outgoing visit, else they carry on."""
        t = y["traits"]
        return ("help" if t["agreeableness"] > 600 and self._neighbor_gift(y) else "keep_away" if t["emotionality"] > 600
                else "visit" if t["extraversion"] > 500 else "carry_on")

    def _neighbor_resolve(self, y: dict, eid: int, x: int):
        """The channel's answer, by rule: a receipt that names whom it is about, then the step it starts."""
        pick = self._neighbor_pick(y)
        if pick == "help" and x in self._talk_guard(y):  # say-1: words alone never move goods (review of d22b24e)
            pick = "visit"
        self._receipt(y, eid, pick, True, {"visit": "going to see them", "help": "taking them something",
                                           "keep_away": "keeping away", "carry_on": "carrying on"}[pick], extra={"about": x})
        if pick == "carry_on":
            return
        if y["intent"] and not self._step_held(y):  # as a deliberation that replaces an intent records it (review on #62)
            self._emit("intent_dropped", "rule", y["id"], {"i": y["intent"]["i"], "why": "replaced"}, [y["intent"]["event"]])
            self._intent_clear(y)
        do = {"visit": "seek", "keep_away": "avoid"}.get(pick) or ("give_" + self._neighbor_gift(y))
        left = max(1, y["sleep_tick"] - self.state["tick"]) if pick == "keep_away" else STEP_TICKS.get(do, DEFAULT_STEP_TICKS)
        grant = self._agenda_take(y, "neighbor")
        self._agenda_put(y, grant, {"do": do, "target": x, "left": left, "event": eid})

    def _note_remedy_bystanders(self, giver: dict, receiver: dict, trade: bool = False):
        sk = self.state.get("sick")
        if not sk or str(receiver["id"]) not in sk.get("ill", {}):
            return
        dosed = str(receiver["id"]) in sk.get("dosed", {})
        fam = self.state["families"][receiver["family"]]["members"]
        dosed_status = self._sick_status(receiver["id"]) if dosed else ""
        action = (f"saw {receiver['name']} get a remedy from {giver['name']}" if trade
                  else f"saw {giver['name']} give {receiver['name']} a remedy")
        for o in self.state["agents"]:
            if o["id"] in (giver["id"], receiver["id"]) or o["asleep"] or not self._near(receiver, o):
                continue
            # Only the household knows about an earlier dose at home.
            detail = (f"{receiver['name']} {dosed_status}" if dosed and o["id"] in fam
                      else f"{receiver['name']} now holds a remedy")
            self._note(o["id"], f"{action} ({detail})")

    def _note_remedy_handover(self, a: dict, b: dict, eid: int):
        goods, sk = self._goods(), self.state.get("sick")
        if not goods or not sk or not (0 <= eid < len(self.events)):
            return
        sick_goods = [g for g, row in goods["items"].items() if row["use"] == "sick"]
        if not sick_goods:
            return
        ev, agents = self.events[eid], self.state["agents"]
        giver = receiver = None
        trade = False
        if ev.kind == "receipt" and ev.data.get("ok"):
            if ev.data.get("action") == "offer" and ev.data.get("why") == "gave":
                deal = next((self.events[p] for p in ev.parents if 0 <= p < len(self.events)
                             and self.events[p].kind == "deal" and self.events[p].data.get("ok")), None)
                if deal is not None and any((deal.data.get("gives") or {}).get(g, 0) > 0 for g in sick_goods):
                    giver, receiver = agents[deal.data["from"]], agents[deal.data["to"]]
            elif ev.data.get("action") in ("trade", "buy_good"):
                if any((ev.data.get("goods") or {}).get(g, 0) > 0 for g in sick_goods):
                    receiver, giver, trade = agents[ev.actor], agents[ev.data["to"]], True
        elif ev.kind in ("kept", "mended") and not ev.data.get("alone"):
            if any((ev.data.get("gives") or {}).get(g, 0) > 0 for g in sick_goods):
                giver, receiver = agents[ev.actor], agents[ev.data["to"]]
        if giver is not None and receiver is not None:
            self._note_remedy_bystanders(giver, receiver, trade=trade)

    def _note_remedy_deal(self, e):
        goods, sk = self._goods(), self.state.get("sick")
        if not goods or not sk or e.kind != "deal" or not e.data.get("ok"):
            return
        d = e.data
        if d.get("move") == "offer" and not d.get("gets") and len(e.parents) == 1:
            return  # one-way gifts already went through _offer_gift -> _close_contact
        sick_goods = [g for g, row in goods["items"].items() if row["use"] == "sick"]
        if not sick_goods:
            return
        agents = self.state["agents"]
        frm, to = d.get("from"), d.get("to")
        if frm is None or to is None:
            return
        gives, gets = d.get("gives") or {}, d.get("gets") or {}
        if any(gives.get(g, 0) > 0 for g in sick_goods):
            self._note_remedy_bystanders(agents[frm], agents[to], trade=bool(gets))
        if any(gets.get(g, 0) > 0 for g in sick_goods):
            self._note_remedy_bystanders(agents[to], agents[frm], trade=bool(gives))

    def _close_contact(self, a: dict, b: dict, eid: int):
        """A visit or a gift between two people: if one is sick the other may catch it (catch_visit_pm), and a
        visitor from outside the family now carries word of the sickness (neighbor-1)."""
        sk = self.state.get("sick")
        if not sk:
            return
        self._note_remedy_handover(a, b, eid)
        if "news" not in sk:
            return
        p = self.state["stakes"]["neighbor"]["catch_visit_pm"]
        for x, y in ((a, b), (b, a)):
            if str(x["id"]) not in sk["ill"]:
                continue
            if y["family"] != x["family"]:
                sk["carry"].setdefault(str(y["id"]), {}).setdefault(str(x["id"]), eid)
            if (str(y["id"]) not in sk["ill"] and str(y["id"]) not in sk["immune"]
                    and self.rng.at(f"catch-visit:{y['id']}", self.state["tick"], 0, 999) < p):
                self._make_sick(y, [eid, sk["src"][str(x["id"])]], x["place"], x["id"])

    # ------------------------------------------------------------------ the sick ask
    def _sick_detail_status(self, a: dict) -> str:
        if not self._goods():
            return ""
        st = self._sick_status(a["id"])
        return f" ({st})" if st else ""

    def _sick_detail(self, a: dict) -> str:
        """The piloted ask (B5, pack sha 163da069...c5b5): facts only, no cue words (L25)."""
        left = self._sick_days_left(a["id"])
        pay = "about half the food" if a["role"] == "farmer" else "about half the coin"
        return (f"you are sick{self._sick_detail_status(a)}; it passes in about {left} days."
                f" At work today you would make {pay} you make when"
                f" well, and people near you can catch it. Answering work sends you to the {WORKPLACE[a['role']]} at"
                f" half pace; answering home keeps you at home all day, earning nothing, and nobody catches it from you")

    def _sick_ask(self, a: dict):
        """Once a day, from its first waking tick, a sick working adult is asked: work or home. A possessed body
        is the player's to move: it gets no ask, and it is still sick."""
        sk = self.state.get("sick")
        if not sk or str(a["id"]) not in sk["ill"] or a["role"] in ("child", "elder") or self._possessed(a):
            return
        tick, d = self.state["tick"], self.state["tick"] // TICKS_PER_DAY
        woke = tick - (a["sleep_tick"] - (1440 - a["rhythm"]["sleep_need_min"]) // 10)
        if sk["asked"].get(str(a["id"])) == d or woke < 1 or (a["occasion"] or {}).get("why") == "sick":
            return
        sk["asked"][str(a["id"])] = d
        self._occasion(a, "sick", a["cognition"]["deliberation_threshold"], event=sk["src"][str(a["id"])],
                       detail=self._sick_detail(a))

    def _sick_resolve(self, a: dict, out: dict, eid: int):
        """The sick ask's answer, as a receipt marked sick: home keeps the body home until bed; work sends it to
        work. Anything else is refused as an unknown action is elsewhere."""
        pick = out.get("action") if out.get("action") in SICK_ACTIONS else None
        if pick is None:  # as an unknown action anywhere else
            return self._receipt(a, eid, str(out.get("action")), False, "unparseable or unknown action", extra={"sick": 1})
        self._receipt(a, eid, pick, True, "stays home sick" if pick == "home" else "works sick", extra={"sick": 1})
        grant = self._agenda_take(a, "oneoff")
        if pick == "home":
            if a["intent"] is not None and not self._step_held(a):
                self._emit("intent_dropped", "rule", a["id"], {"i": a["intent"]["i"], "why": "sick"},
                           [a["intent"]["event"]])
                self._intent_clear(a)
            self._agenda_put(a, grant, {"do": "home", "target": None, "left": max(1, a["sleep_tick"] - self.state["tick"]),
                                        "event": eid})
        elif pick == "work":
            self._agenda_put(a, grant, {"do": "work", "target": None, "left": DEFAULT_STEP_TICKS, "event": eid})
