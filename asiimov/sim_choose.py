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

from .goods import bare, count_words
from .memory import assemble_prompt, prompt_hash, SCHEMA, DELIBERATE_LINE
from .minds import MindRequest

CHOOSE_ATTEMPT = 9  # the choice's mind event, found by the villager, the tick and this (minds.mind_key)
ACTS = ("buy", "stock_up", "haggle", "barter", "ask_kin", "stall", "go_without")
WHO_ACTS = {"buy": "maker", "stock_up": "maker", "haggle": "maker", "barter": "maker", "ask_kin": "kin"}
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
        makers = [o for o in ag if o["role"] == need and o["family"] != a["family"] and o["id"] != a["id"]]
        kin = [ag[m] for m in fam if m != a["id"] and not self._possessed(ag[m]) and ag[m]["inv"][good] > 0]
        return makers, kin

    def _choose_situation(self, a: dict, need: str, makers: list, kin: list) -> str:
        good = self._good_of(need)
        row = self._goods()["items"][good]
        price = self._good_price(good)
        ill = self.state.get("sick", {}).get("ill", {})
        if row["use"] == "work":
            lack = (f"You have no {bare(good)} left for tomorrow's work. Without {bare(good)} your work goes at half "
                    f"pace, and you earn less." if self._ahead(a, need) < 1 else
                    f"You have {bare(good)} for today only.")
        else:
            sick = [self.state["agents"][m]["name"] for m in self.state["families"][a["family"]]["members"]
                    if str(m) in ill]
            lack = (f"{', '.join(sick)} {'is' if len(sick) == 1 else 'are'} sick at home and the house has no "
                    f"{bare(good)}. A remedy makes a sickness end sooner.")
        rel = a["relationships"]
        lines = [f"Day {self.state['tick'] // 144}, {self._hour():02d}:00.", lack,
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
        lines.append("What do you do about it? act: buy (from a maker, at the price), stock_up (buy extra to keep), "
                     "haggle (ask a maker for one coin less), barter (offer a maker 1 food a unit instead of coin), "
                     "ask_kin (ask someone in your family for one), stall (buy at the goods stall), go_without. "
                     "who: the person you go to, by name, or nobody. Think first, in your own way.")
        return "\n".join(lines)

    def _choose_ask(self, a: dict, need: str) -> dict | None:
        """Ask a's mind what it does about `need` today, record the call, and return the checked pick
        {"act", "who"} or None (the rule decides)."""
        makers, kin = self._choose_menu(a, need)
        situation = self._choose_situation(a, need, makers, kin)
        prompt, _ = assemble_prompt(a, self.state, "choose", situation,
                                    edit=lambda s: {**s, "schema": SCHEMA.replace(DELIBERATE_LINE, CHOOSE_LINE, 1)})
        names = {o["name"]: o["id"] for o in makers + kin}
        acts = [x for x in ACTS if not (x == "stall" and "goods_stall" not in self.state)
                and not (x == "ask_kin" and not kin)]
        view = {"choose": {"need": need, "acts": acts, "who": sorted(names) + [NOBODY],
                           "makers": [o["name"] for o in makers], "kin": [k["name"] for k in kin]},
                "traits": json.loads(json.dumps(a["traits"])), "role": a["role"]}
        req = MindRequest("choose", a["id"], self.state["tick"], prompt, prompt_hash(prompt), view,
                          attempt=CHOOSE_ATTEMPT)
        reply = self.mind.decide(req)  # lint: allow order -- choose-1 feasibility hack: asked in place, serially in agent order (deterministic, replay serves it by key); a real build files it for _commit
        try:
            out = json.loads(reply.raw_output)
        except (ValueError, TypeError):
            out = None
        pick, why = self._choose_check(out, acts, names, {o["id"] for o in makers}, {k["id"] for k in kin})
        from .memory import tokens
        data = {"kind": "choose", "attempt": CHOOSE_ATTEMPT, "need": need,
                "pick": pick or {}, "why": why}
        eid = self._emit_mind(req, reply, data, [], tokens(prompt))
        if pick is not None:
            pick["event"] = eid
            if isinstance(out, dict) and isinstance(out.get("says"), str):
                pick["says"] = out["says"][:300]
            if isinstance(out, dict) and isinstance(out.get("thought"), str):
                self._note(a["id"], f"I thought: {out['thought'][:200]}")
        return pick

    @staticmethod
    def _choose_check(out, acts, names, makers, kin) -> tuple[dict | None, str]:
        if not isinstance(out, dict) or out.get("act") not in acts:
            return None, "no act read"
        act, who = out["act"], out.get("who")
        need = WHO_ACTS.get(act)
        if need is None:
            return {"act": act, "who": None}, "ok"
        tid = names.get(who) if isinstance(who, str) else None
        if tid is None:
            return None, "nobody named"
        if tid not in (makers if need == "maker" else kin):
            return None, f"{who} can't be asked to {act}"
        return {"act": act, "who": tid}, "ok"

    def _choose_due(self, a: dict, need: str) -> str:
        """In _goods_due, for a need the rule would buy now: "go" when a run started, "wait" when the choice waits on
        someone asleep, "skip" when nothing happens today, "rule" for the rule's own run."""
        from .sim import TICKS_PER_DAY
        day = self.state["tick"] // TICKS_PER_DAY
        picks = a.setdefault("choices", {})
        p = picks.get(need)
        if p is None or p["day"] != day:
            got = self._choose_ask(a, need)
            p = picks[need] = {"day": day, **(got or {"act": "rule", "who": None})}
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
            from .sim_base import DEFAULT_STEP_TICKS
            eid = self._emit("trade_due", "rule", a["id"], {"to": None, "need": need, "act": "stall"}, [p["event"]])
            a.setdefault("trade_try", {})[need] = day
            a["override"] = {"do": "shop", "target": None, "left": DEFAULT_STEP_TICKS, "event": eid, "good": good}
            return "go"
        b = self.state["agents"][p["who"]]
        if b["asleep"]:
            return "wait"
        if p["act"] in ("buy", "stock_up", "haggle", "barter") and b["role"] == need:
            a.setdefault("suppliers", {})[need] = b["id"]
            a.setdefault("supply_failed", {})[need] = 0
        eid = self._emit("trade_due", "rule", a["id"], {"to": b["id"], "need": need, "act": p["act"]}, [p["event"]])
        a["override"] = {"do": "trade", "target": b["id"], "left": self.state["stakes"]["trade"]["step_ticks"],
                         "event": eid, "need": need, "how": p["act"], **({"says": p["says"]} if p.get("says") else {})}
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
        if how == "ask_kin":
            spare = b["inv"][good] - (1 if b["role"] in self._goods()["items"][good]["users"] else 0)
            limit = 300 + agr // 2 + max(0, aff) // 4
            if spare < 1 or roll >= limit:
                self._note(a["id"], f"{b['name']} would not give me {bare(good)}")
                self._note(b["id"], f"I did not give {a['name']} any {bare(good)}")
                return self._receipt(a, eid, "kin_good", False, "kin refused" if spare >= 1 else "none to sell",
                                     extra={**to, "roll": roll, "limit": limit})
            b["inv"][good] -= 1
            a["inv"][good] += 1
            self._note(a["id"], f"{b['name']} gave me {count_words(good, 1)}")
            self._note(b["id"], f"I gave {a['name']} {count_words(good, 1)}")
            return self._receipt(a, eid, "kin_good", True, "supplied", extra={**to, "goods": {good: 1}, "roll": roll,
                                                                           "limit": limit})
        n = min(1, self._sellable(b, good))
        if n <= 0:
            self._note(a["id"], f"{b['name']} had no {bare(good)} to sell")
            return self._receipt(a, eid, how, False, "none to sell", extra=to)
        if how == "haggle":
            limit = 150 + agr // 3 + max(0, aff) // 3
            cost = max(0, price - 1)
            if roll >= limit or a["inv"]["coin"] < cost:
                self._note(a["id"], f"{b['name']} would not sell me {bare(good)} for less")
                self._note(b["id"], f"{a['name']} tried to haggle me down on {bare(good)}; I said no")
                r = self._met(b, a["id"])
                r["affinity"] = max(-1000, r["affinity"] - 10)
                return self._receipt(a, eid, "haggle", False, "refused", extra={**to, "roll": roll, "limit": limit})
            a["inv"]["coin"] -= cost
            b["inv"]["coin"] += cost
            a["inv"][good] += 1
            b["inv"][good] -= 1
            self._note(a["id"], f"I talked {b['name']} down to {cost} coin for {count_words(good, 1)}")
            self._note(b["id"], f"{a['name']} talked me down to {cost} coin for {count_words(good, 1)}")
            return self._receipt(a, eid, "haggle", True, "bought", extra={**to, "coin": cost, "goods": {good: 1},
                                                                          "roll": roll, "limit": limit})
        if how == "barter":
            hungry = b["inv"]["food"] <= 1
            limit = (700 if hungry else 200) + agr // 4
            if roll >= limit or a["inv"]["food"] < 1:
                self._note(a["id"], f"{b['name']} would not take food for {bare(good)}")
                self._note(b["id"], f"{a['name']} offered me food for {bare(good)}; I said no")
                return self._receipt(a, eid, "barter", False, "refused",
                                     extra={**to, "roll": roll, "limit": limit})
            a["inv"]["food"] -= 1
            b["inv"]["food"] += 1
            a["inv"][good] += 1
            b["inv"][good] -= 1
            self._note(a["id"], f"I traded {b['name']} 1 food for {count_words(good, 1)}")
            self._note(b["id"], f"{a['name']} traded me 1 food for {count_words(good, 1)}")
            return self._receipt(a, eid, "barter", True, "bought", extra={**to, "food": 1, "goods": {good: 1},
                                                                          "roll": roll, "limit": limit})
        raise AssertionError(how)
