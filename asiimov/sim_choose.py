"""choose-1 (feasibility bet, joon 2026-12-10 06:56Z): a villager's mind chooses its economic act.

Behind the goods stake's `choose` key (--goods-choose; a world without it never asks). Where the goods rule
(Economy._goods_due) would send a villager to buy a good it is short of, the engine first asks its mind, once per
need a day, with what the villager feels and knows: what it lacks and what that costs it, what it holds, who makes
the good and at what price, how it stands with each of them (liking, a broken word, a maker who had none last
time), the stall's price, and which of its family hold one. The mind picks one act from a menu every villager gets
in the same words (DRIVES RULE: souls differ by their traits and memories, never by action words in the prompt):

  buy        go to a maker and buy at the price (the rule's own run, at the maker it names)
  stock_up   the same, and buy two days more than the rule would
  haggle     go to a maker and ask for it one coin cheaper; the maker's nature decides (a keyed roll)
  barter     go to a maker and offer food instead of coin, one food a unit; the maker's nature and hunger decide
  ask_kin    go to a family member who holds one and ask for it; their nature decides
  stall      buy at the goods stall (a world with one)
  go_without nothing today

The words come back with it: a private thought and a line it says to whoever it goes to. The engine checks the
act (the person named is one the prompt listed and fits the act; coin or food enough) and settles it; anything it
can't read or check falls back to the rule, so a silent mind changes nothing. Words propose, the ledger moves state.
"""
import json

from . import claims as claim_rules
from .goods import bare, count_words
from .memory import assemble_prompt, prompt_hash, SCHEMA, DELIBERATE_LINE
from .minds import MindRequest
from .sim_base import DEFAULT_STEP_TICKS, TICKS_PER_DAY

# Engine 158 (§3.3, check 1's KNOWN choose_clock): the choose call's Now opens on the clock every other prompt says,
# the day as claims.day_name names it and the minutes ("Day 1, 03:10."), not the day counted from 0 and the hour
# alone ("Day 0, 03:00."). A prompt seam: False for 157.
CHOOSE_CLOCK = True
CHOOSE_ATTEMPT = 9  # the choice's mind event, found by the villager, the tick and this (minds.mind_key)
ACTS = ("buy", "stock_up", "haggle", "barter", "ask_kin", "ask_kin_food", "stall", "go_without")
KIN_ACTS = ("ask_kin", "ask_kin_food")  # asks of one's own family, never the need's maker
WHO_ACTS = {"buy": "maker", "stock_up": "maker", "haggle": "maker", "barter": "maker", "ask_kin": "kin", "ask_kin_food": "fam"}
CHOOSE_LINE = ('For kind=choose: {"thought":"...","act":"' + "|".join(ACTS) + '","who":"a name or nobody",'
               '"says":"what you say to them, or empty"}')
NOBODY = "nobody"


def _feel(aff: int) -> str:
    return ("you dislike them" if aff <= -200 else "you are wary of them" if aff < 0 else
            "you have no strong feeling about them" if aff < 150 else "you like them" if aff < 400 else
            "you are close to them")


class Choose:
    def _choosing(self) -> bool:
        g = self._goods()
        return bool(g and g.get("choose"))

    def _choose_menu(self, a: dict, need: str) -> tuple[list, list]:
        """(makers, kin) the prompt lists: the need's makers outside a's family, and a's family members (not a held
        body) who hold a unit of the good."""
        ag, good = self.state["agents"], self._good_of(need)
        fam = self.state["families"][a["family"]]["members"]
        makers = [o for o in ag if o["role"] == self._maker_of(need) and o["family"] != a["family"] and o["id"] != a["id"]
                  and not self._possessed(o)]  # a body the player holds sells by the player's answer (the rule's path)
        kin = [ag[m] for m in fam if m != a["id"] and not self._possessed(ag[m]) and ag[m]["inv"][good] > 0]
        day = self.state["tick"] // TICKS_PER_DAY
        asked = any(p.get("act") == "ask_kin_food" and p["day"] == day for p in a.get("choices", {}).values()) \
            or self._asked_kin_today(a, day)
        fed = [] if asked or self.state["tick"] < a["cooldown_until"] else \
            [ag[m] for m in fam if m != a["id"] and not self._possessed(ag[m]) and ag[m]["inv"]["food"] >= 2]
        return makers, kin, fed

    def _asked_kin_today(self, a: dict, day: int) -> bool:
        """Whether a has asked its family for food today by any path (its own ask_kin act): a chosen ask is the
        same ask, so it never makes a second one in a day."""
        for e in reversed(self.events):
            if e.tick < day * TICKS_PER_DAY:
                return False
            if e.kind == "receipt" and e.actor == a["id"] and e.data.get("action") == "ask_kin":
                return True
        return False

    def _choose_situation(self, a: dict, need: str, makers: list, kin: list, fed: list = ()) -> str:
        good = self._good_of(need)
        row = self._goods()["items"][good]
        price = self._good_price(good)
        ill = self.state.get("sick", {}).get("ill", {})
        own = " and ".join(bare(g) for g in self._goods_made(a["role"]))  # step 3b: a maker of two goods names both
        if good in self._wear():  # step 3a: a tool that wore out
            lack = (f"You have no {bare(good)} in hand. Without {bare(good)} your work goes at half pace, and you "
                    f"earn less.")
        elif self._takes(a, good):  # step 3a: what its own good is made of
            lack = (f"You have no {bare(good)} to make {own} of. Without {bare(good)} you make none."
                    if self._lacks(a, need) else f"You are running low on {bare(good)} to make {own} of.")
        elif row["use"] == "work":
            lack = (f"You have no {bare(good)} left for tomorrow's work. Without {bare(good)} your work goes at half "
                    f"pace, and you earn less." if self._ahead(a, need) < 1 else
                    f"You have {bare(good)} for today only.")
        else:
            sick = [self.state["agents"][m]["name"] for m in self.state["families"][a["family"]]["members"]
                    if str(m) in ill]
            lack = (f"{', '.join(sick)} {'is' if len(sick) == 1 else 'are'} sick at home and the house has no "
                    f"{bare(good)}. A remedy makes a sickness end sooner.")
        rel = a["relationships"]
        tick = self.state["tick"]
        m = (tick % TICKS_PER_DAY) * 10
        now = f"{claim_rules.day_name(tick, TICKS_PER_DAY)}, {m // 60:02d}:{m % 60:02d}." if CHOOSE_CLOCK else \
            f"Day {tick // TICKS_PER_DAY}, {self._hour():02d}:00."
        lines = [now, lack,
                 f"You hold {a['inv']['coin']} coin and {a['inv']['food']} food.",
                 f"One unit of {bare(good)} costs {price} coin in the village today.",
                 f"Who makes {bare(good)}:"]
        for o in makers:
            r = rel.get(str(o["id"]))
            bits = [f"{o['name']} ({o['role']})"]
            mine = a.get("suppliers", {}).get(need) == o["id"]
            bits.append("you have never dealt with them" if r is None and not mine else _feel((r or {}).get("affinity", 0)))
            if self._broken_to(a, o["id"]) is not None:
                bits.append("they broke their word to you and have not made good")
            if mine:
                bits.append("you bought from them before" + (
                    ", but last time they had none to sell" if a.get("supply_failed", {}).get(need) else ""))
            if str(o["id"]) in ill:
                bits.append("they are sick")
            lines.append("- " + ", ".join(bits))
        if "goods_stall" in self.state:
            st = self.state["goods_stall"][good]["stock"]
            lines.append(f"The goods stall at the market sells {bare(good)} at {price} coin a unit"
                         + ("." if st > 0 else ", but it has none now."))
        if kin:
            lines.append("In your family: " + "; ".join(f"{k['name']} holds {count_words(good, k['inv'][good])}"
                                                        for k in kin) + ".")
        if fed:
            lines.append("Food in your family: " + "; ".join(f"{k['name']} has {k['inv']['food']}" for k in fed) + ".")
        lines.append("What do you do about it? act: buy (from a maker, at the price), stock_up (buy extra to keep), "
                     "haggle (ask a maker for one coin less), barter (offer a maker 1 food a unit instead of coin), "
                     "ask_kin (ask someone in your family for one), ask_kin_food (ask someone in your family for 1 food), stall (buy at the goods stall), go_without. "
                     "who: the person you go to, by name, or nobody. Think first, in your own way.")
        return "\n".join(lines)

    def _choose_file(self, a: dict, need: str):
        """File a's choose call about `need` for this tick's commit round (Sim._commit asks it with the tick's
        decisions and lands it in _order, _choose_land). Until it lands the villager waits."""
        from .memory import tokens
        makers, kin, fed = self._choose_menu(a, need)
        situation = self._choose_situation(a, need, makers, kin, fed)
        prompt, _ = assemble_prompt(a, self.state, "choose", situation,
                                    edit=lambda s: {**s, "schema": SCHEMA.replace(DELIBERATE_LINE, CHOOSE_LINE, 1)})
        names = {o["name"]: o["id"] for o in makers + kin + fed}
        acts = [x for x in ACTS if not (x == "stall" and "goods_stall" not in self.state)
                and not (x == "ask_kin" and not kin) and not (x == "ask_kin_food" and not fed)]
        view = {"choose": {"need": need, "acts": acts, "who": sorted(names) + [NOBODY],
                           "makers": [o["name"] for o in makers], "kin": [k["name"] for k in kin],
                           "fed": [k["name"] for k in fed]},
                "traits": json.loads(json.dumps(a["traits"])), "role": a["role"]}
        req = MindRequest("choose", a["id"], self.state["tick"], prompt, prompt_hash(prompt), view,
                          attempt=CHOOSE_ATTEMPT)
        sets = (names, {o["id"] for o in makers}, {k["id"] for k in kin}, {k["id"] for k in fed})
        self.chooses[a["id"]] = (req, tokens(prompt), {"kind": "choose", "attempt": CHOOSE_ATTEMPT, "need": need},
                                 lambda req, reply, data, pt: self._choose_land(req, reply, data, pt, acts, *sets))

    def _choose_land(self, req, reply, data, prompt_tokens, acts, names, makers, kin, fed):
        """A choose call lands: its mind event (the checked pick and why), and the pick held for today. Anything
        it can't read or check leaves the day's errand to the rule."""
        a = self.state["agents"][req.agent_id]
        try:
            out = json.loads(reply.raw_output)
        except (ValueError, TypeError):
            out = None
        pick, why = self._choose_check(out, acts, names, makers, kin, fed)
        eid = self._emit_mind(req, reply, {**data, "pick": pick or {}, "why": why}, [], prompt_tokens)
        p = a["choices"][data["need"]]
        p.update(pick or {"act": "rule", "who": None})
        if pick is not None:
            p["event"] = eid
            if isinstance(out.get("says"), str) and out["says"]:
                p["says"] = out["says"][:300]
            if isinstance(out.get("thought"), str) and out["thought"]:
                self._note(a["id"], f"I thought: {out['thought'][:200]}")

    @staticmethod
    def _choose_check(out, acts, names, makers, kin, fed=frozenset()) -> tuple[dict | None, str]:
        if not isinstance(out, dict) or out.get("act") not in acts:
            return None, "no act read"
        act, who = out["act"], out.get("who")
        need = WHO_ACTS.get(act)
        if need is None:
            return {"act": act, "who": None}, "ok"
        tid = names.get(who) if isinstance(who, str) else None
        if tid is None:
            return None, "nobody named"
        if tid not in {"maker": makers, "kin": kin, "fam": fed}[need]:
            return None, f"{who} can't be asked to {act}"
        return {"act": act, "who": tid}, "ok"

    def _choose_due(self, a: dict, need: str) -> str:
        """In _goods_due, for a need the rule would buy now: "go" when a run started, "wait" when the choice waits on
        someone asleep, "skip" when nothing happens today, "rule" for the rule's own run."""
        day = self.state["tick"] // TICKS_PER_DAY
        picks = a.setdefault("choices", {})
        p = picks.get(need)
        if p is None or p["day"] != day:
            if a["id"] in self.chooses:
                return "go"  # one call a tick: its other need waits a tick
            picks[need] = {"day": day, "act": "asked", "who": None}
            self._choose_file(a, need)
            return "go"  # it waits for its own call, which lands at this tick's commit
        if p["act"] == "rule":
            return "rule"
        if p["act"] == "go_without":
            a.setdefault("trade_try", {})[need] = day
            return "skip"
        if p["act"] == "stall":
            good = self._good_of(need)
            if self.state["goods_stall"][good]["stock"] <= 0:
                a.setdefault("trade_try", {})[need] = day
                return "skip"
            if (grant := self._agenda_take(a, "choose_shop")) is None:
                return "wait"
            eid = self._emit("trade_due", "rule", a["id"], {"to": None, "need": need, "act": "stall"}, [p["event"]])
            a.setdefault("trade_try", {})[need] = day
            self._agenda_put(a, grant, {"do": "shop", "target": None, "left": DEFAULT_STEP_TICKS, "event": eid, "good": good})
            return "go"
        b = self.state["agents"][p["who"]]
        if b["asleep"] or (grant := self._agenda_take(a, "choose_trade")) is None:
            return "wait"
        if p["act"] in ("buy", "stock_up", "haggle", "barter") and b["role"] == self._maker_of(need):
            sup, load = a.setdefault("suppliers", {}), self.state["trade_load"]
            if sup.get(need) != b["id"]:  # the rule's customer counts follow the mind's pick, as _supplier's own
                if sup.get(need) is not None and load.get(str(sup[need]), 0) > 0:
                    load[str(sup[need])] -= 1
                load[str(b["id"])] = load.get(str(b["id"]), 0) + 1
            sup[need] = b["id"]
            a.setdefault("supply_failed", {})[need] = 0
        eid = self._emit("trade_due", "rule", a["id"], {"to": b["id"], "need": need, "act": p["act"]}, [p["event"]])
        self._agenda_put(a, grant, {"do": "trade", "target": b["id"], "left": self.state["stakes"]["trade"]["step_ticks"],
                                    "event": eid, "need": need, "how": p["act"], **({"says": p["says"]} if p.get("says") else {})})
        return "go"

    def _choose_settle(self, a: dict, b: dict, eid: int, parents, how: str, need: str, says: str | None) -> int:
        """The chosen act lands where a meets b. buy and stock_up are the rule's own sale (_goods_trade); the rest
        are settled here by the other's nature (a keyed roll), and logged as their own receipts."""
        good = self._good_of(need)
        price = self._good_price(good)
        if says:
            self._note(b["id"], f'{a["name"]} came to me and said: "{says}"')
            self._emit("said_choose", "rule", a["id"], {"to": b["id"], "says": says, "act": how}, [eid])
        to = {"to": b["id"]}
        rel_b = self._rel(b, a["id"])
        aff, agr = rel_b["affinity"], b["traits"]["agreeableness"]
        roll = self.rng.at(f"choose:{a['id']}:{b['id']}", self.state["tick"], 0, 999)
        if how in KIN_ACTS and self._possessed(b):  # the player took the kin's body on the way: its hands and its
            self._note(a["id"], f"{b['name']} was busy and did not answer me")  # word are the player's, never
            return self._receipt(a, eid, "kin_good", False, "busy", extra=to)  # a rule's or a roll's
        if how == "ask_kin_food":  # the villager's own ask_kin, by its own rule and limits (sim_talk._person_act),
            if self._asked_kin_today(a, self.state["tick"] // TICKS_PER_DAY):  # and never a second ask in a day
                return self._receipt(a, eid, "ask_kin", False, "already asked", extra=to)
            return self._person_act(a, "ask_kin", b["id"], eid)
        if how == "ask_kin":
            spare = b["inv"][good] - (1 if b["role"] in self._goods()["items"][good]["users"] else 0)
            limit = 300 + agr // 2 + max(0, aff) // 4
            if spare < 1:
                self._note(a["id"], f"{b['name']} had no {bare(good)} to spare")
                return self._receipt(a, eid, "kin_good", False, "none to sell", extra=to)
            if roll >= limit:
                self._note(a["id"], f"{b['name']} would not give me {bare(good)}")
                self._note(b["id"], f"did not give {a['name']} any {bare(good)}")
                self._face(a, b)  # met-truth: they stood face to face
                return self._receipt(a, eid, "kin_good", False, "kin refused",
                                     extra={**to, "roll": roll, "limit": limit})
            b["inv"][good] -= 1
            a["inv"][good] += 1
            self._note(a["id"], f"{b['name']} gave me {count_words(good, 1)} when I asked")
            self._note(b["id"], f"gave {count_words(good, 1)} to {a['name']}, who asked")
            self._face(a, b)  # met-truth: they stood face to face
            return self._receipt(a, eid, "kin_good", True, "supplied", extra={**to, "goods": {good: 1}, "roll": roll,
                                                                           "limit": limit})
        n = min(1, self._sellable(b, good))
        if n <= 0:
            self._note(a["id"], f"{b['name']} had no {bare(good)} to sell")
            return self._receipt(a, eid, how, False, "none to sell", extra=to)
        if how == "haggle":
            limit = 150 + agr // 3 + max(0, aff) // 3
            cost = max(1, price - 1)  # a haggle never takes a good for nothing
            if a["inv"]["coin"] < cost:
                return self._receipt(a, eid, "haggle", False, "no coin", extra=to)
            if roll >= limit:
                self._note(a["id"], f"{b['name']} would not sell me {bare(good)} for less")
                self._note(b["id"], f"{a['name']} tried to haggle me down on {bare(good)}; I said no")
                r = self._rel(b, a["id"])
                r["affinity"] = max(-1000, r["affinity"] - 10)
                self._face(a, b)  # met-truth: they stood face to face
                return self._receipt(a, eid, "haggle", False, "refused", extra={**to, "roll": roll, "limit": limit})
            a["inv"]["coin"] -= cost
            b["inv"]["coin"] += cost
            a["inv"][good] += 1
            b["inv"][good] -= 1
            self._note(a["id"], f"got {count_words(good, 1)} from {b['name']} for {cost} coin")
            self._note(b["id"], f"sold {count_words(good, 1)} to {a['name']} for {cost} coin")
            self._face(a, b)  # met-truth: they stood face to face
            return self._receipt(a, eid, "haggle", True, "bought", extra={**to, "coin": cost, "goods": {good: 1},
                                                                          "roll": roll, "limit": limit})
        if how == "barter":
            hungry = b["inv"]["food"] <= 1
            limit = (700 if hungry else 200) + agr // 4
            if a["inv"]["food"] < 1:
                return self._receipt(a, eid, "barter", False, "no food to give", extra=to)
            if roll >= limit:
                self._note(a["id"], f"{b['name']} would not take food for {bare(good)}")
                self._note(b["id"], f"{a['name']} offered me food for {bare(good)}; I said no")
                self._face(a, b)  # met-truth: they stood face to face
                return self._receipt(a, eid, "barter", False, "refused", extra={**to, "roll": roll, "limit": limit})
            a["inv"]["food"] -= 1
            b["inv"]["food"] += 1
            a["inv"][good] += 1
            b["inv"][good] -= 1
            self._note(a["id"], f"got {count_words(good, 1)} from {b['name']} for 1 food")
            self._note(b["id"], f"sold {count_words(good, 1)} to {a['name']} for 1 food")
            self._face(a, b)  # met-truth: they stood face to face
            return self._receipt(a, eid, "barter", True, "bought", extra={**to, "food": 1, "goods": {good: 1},
                                                                          "roll": roll, "limit": limit})
        raise AssertionError(how)
