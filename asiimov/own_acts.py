"""record-lines (a), engine 82 (Steering 2026-12-08 17:08Z, plan/realness-checks.md "Steering on [6]'s attribution";
r041): a villager's own acts of today and yesterday, read from the log, as an answer's prompt shows them ahead of its
other "# Earlier" lines. Asked "What did you do yesterday?", 32B put a gift of the day before on yesterday: that day's
kept food and its no to a kinsman were in no line of the prompt (Earlier showed its 8 most important notes, and a no
writes no note for the one who says it). The lines come from the log, never from notes (a note can be forgotten) and
never from reading the line answered for a day word (the scaling lens: an engine rule over reading the line).

An own act is one of five kinds, each from the events that hold it:
  gave     handed someone food or coin for nothing, asked or not (ask_kin's or ask_food's yes, give_food, give_coin,
           talk-1's and text-1's yes, deal-1's met ask or gift), or lent food on a plea (contract-3)
  refused  said no to someone's ask, where the record holds a no: ask_kin's, ask_food's or buy_from's refusal, a
           plea's no, talk-1's no as the answer's record line counts it, an offer's rolled no that was said (acts,
           Phase 4 step 2: or its mind's no, as its decision's recorded reply holds it)
  kept     handed over what it had promised, or came as it had promised (`kept`)
  broke    a promise of its own fell due unkept (`breach`)
  mended   made good a word it broke (`mended`)
Each is said in the words of the note the engine writes the actor for it, "day N HH:MM" first as Earlier's lines are,
so a note of the same act among Earlier's other lines is the same line and is shown once (Sim._own_lines). A no, which
writes the one who said it no note but a plea's, is said as its claim says it at hop 0 ("X asked me for food, and I said
no"; an offer's no as offer_no and want_no do). A refused sale is "X asked to buy food from me, and I said no": the
claim a villager holds of a sale it refused the player (bought_no) names the price, which the refusal's own events don't
hold. Not own acts here: a sale or a trade (both sides hand something over), an agreement with a promise in it (its
promise is "# My promises", and its end is kept, broke or mended), a thing handed (only a player's body hands things),
the engine's own no ("nothing to spare", or a yes that couldn't be had), a no forced inside talk-1's wait (uncounted, as
the answer's record line has it), a typed line's held no (text-1 holds a decision for the day; no ask is read from
typed words), and a promise made.
"""
import json

from . import claims as claim_rules
from .contracts import PLAN_WAIT, T1_FOOD, due_words, plan_words, plan_x, work_act
from .sim_base import TALK_MOVES, TICKS_PER_DAY, offer_empty, offer_side
from .sim_talk import DEAL_MOVE

OWN_ACTS = True  # False: 81's answers, with no own acts (a test that pins an earlier engine's bytes asks for that)
# The most own acts an answer's Earlier shows, newest first; past it, "And N more." Sized on the 81-shaped worlds: the
# most at any answer was 8 in the two real-mind worlds (realness-81 s17, s18: 113 answers, mean 1.4, p95 5), and 9 in
# check 1's 48 stub, hears and fake worlds with every stake on (3,300 answers, mean 1.55, p95 5, p99 6; 6 over 8, which
# say "And 1 more."). The longest whole block there was 574 characters (~145 tokens); p95 278 (~70).
OWN_SHOWN = 8
OWN_DAYS = 2  # today and yesterday
# talk-1's nos that are no refusal, as the answer's record line counts them (Steering 2026-11-19 01:03Z): a no forced
# by what can't be done, with no decision held, to one who had parted, or inside the wait after a no
TALK_UNCOUNTED = ("food", "coin", "undecided", "apart", "wait", "price")


def _terms(give: dict, want: dict, later: dict) -> tuple:
    """Contracts._terms with the day's name (said=False): each side of an offer with a promise in it, in words."""
    due = due_words(later["due"], TICKS_PER_DAY)

    def side(now, then):
        return " and ".join(([] if offer_empty(now) else [offer_side(now) + " now"])
                            + ([offer_side(then) + " " + due] if then else []))
    return side(give, later["give"]), side(want, later["want"])


def decision(dec) -> str | None:
    """A held decision's answer, read from the log: a roll's (`decided`), or (acts, Phase 4 step 2) a mind's
    (`mind_decide`), whose anything but a parsed yes is a no, as the engine held it (Talk._act_decide)."""
    if dec.kind == "decided":
        return dec.data.get("answer")
    try:
        out = json.loads(dec.mind["raw_output"])
    except (ValueError, TypeError, KeyError, RecursionError):
        out = None
    return "yes" if isinstance(out, dict) and out.get("answer") == "yes" else "no"


def stamp(tick: int) -> str:
    """"day N HH:MM": a note's day and time as Earlier's lines say them (Sim._note, Sim._fall_asleep)."""
    m = (tick % TICKS_PER_DAY) * 10
    return f"day {tick // TICKS_PER_DAY + claim_rules.FIRST_DAY} {m // 60:02d}:{m % 60:02d}"


class OwnActs:
    """Every body's own acts in a log that only grows, read once per event: `by[holder]` is [(event id, tick,
    words)] in log order. Kept beside the Sim, never in its state: it is rebuilt from the log on a replay or a
    resume, and the log alone decides it."""

    def __init__(self, events: list, persistence: bool = False):
        self.events, self.n, self.by, self.due = events, 0, {}, {}
        self.pairs = {} if persistence else None
        self.paid, self.broke = {}, set()  # part B: by clause, what gives paid toward it; the clauses broken
        self.quiet = set()  # 3a: the own acts (by event) that write the one who did them no note: every no but a plea's

    def read(self, agents: list) -> dict:
        for e in self.events[self.n:]:
            self._one(e, agents)
        self.n = len(self.events)
        return self.by

    def _add(self, holder: int, e, text: str, quiet: bool = False):
        self.by.setdefault(holder, []).append((e.id, e.tick, text))
        if quiet:
            self.quiet.add(e.id)

    def _count(self, by: int, to: int, kind: str):
        if self.pairs is not None:
            counts = self.pairs.setdefault((by, to), {})
            counts[kind] = counts.get(kind, 0) + 1

    def history(self, me: int, other: int, name: str) -> list[str]:
        """Lifetime event counts in each direction, independent of notes, recent causes and outstanding balances."""
        lines = []
        for by, to, subject, target in ((me, other, "you", name), (other, me, name, "you")):
            counts = self.pairs.get((by, to))
            if counts:
                lines.append(f"Lifetime from {subject} to {target} — gifts {counts.get('gift', 0)}, "
                             f"loans {counts.get('loan', 0)}, promises broken {counts.get('breach', 0)}, "
                             f"made good {counts.get('mended', 0)}.")
        return lines

    def _one(self, e, agents: list):
        k, d, evs = e.kind, e.data, self.events
        name = lambda i: agents[i]["name"]
        if k == "contract":  # a clause's due time as it stands: a missed hand-over moves it on (Contracts._missed)
            for i, c in enumerate(d["clauses"]):
                self.due[(e.id, i)] = c.get("due")
        elif k == "missed":
            if d.get("due") is not None:
                self.due[(d["contract"], d["clause"])] = d["due"]
            if d.get("pay_due") is not None:  # Engine 158 (F-B): the coin dated after a work clause moves with it
                j = next((j for j, c in enumerate(evs[d["contract"]].data["clauses"]) if c.get("after") == d["clause"]), None)
                if j is not None:
                    self.due[(d["contract"], j)] = d["pay_due"]
        elif k == "receipt":
            act, why = d.get("action"), d.get("why")
            if act == "ask_kin" and why == "kin gave food":
                self._count(d["to"], e.actor, "gift")
                self._add(d["to"], e, f"gave food to {name(e.actor)}")
            elif act == "ask_food" and why == "gave":
                self._count(d["to"], e.actor, "gift")
                self._add(d["to"], e, f"gave 1 food to {name(e.actor)}, who asked")
            elif (act, why) in (("ask_kin", "kin refused"), ("ask_food", "refused")):
                self._add(d["to"], e, f"{name(e.actor)} asked me for food, and I said no", True)
            elif act == "buy_from" and why == "refused":
                self._add(d["to"], e, f"{name(e.actor)} asked to buy food from me, and I said no", True)
            elif act in ("give_food", "give_coin") and why == "gave":
                what = "food" if act == "give_food" else "coin"
                self._count(e.actor, d["to"], "gift")
                self._add(e.actor, e, f"gave {d[what]} {what} to {name(d['to'])}")
            elif act in ("give_food", "give_coin") and why == "paid":  # part B: paid toward what it owed them
                g, key = "food" if act == "give_food" else "coin", tuple(d["toward"])
                terms = evs[key[0]].data["clauses"][key[1]]["what"]
                if d[g] > d["pays"]:
                    self._count(e.actor, d["to"], "gift")
                paid = self.paid.setdefault(key, {})
                paid[g] = paid.get(g, 0) + d["pays"]
                left = {k: v - paid.get(k, 0) for k, v in terms.items() if v - paid.get(k, 0) > 0}
                w, whole = name(d["to"]), offer_side(terms)
                text = f"paid {w} {d['pays']} {g} toward the {whole} I owed them" if left else \
                    f"paid {w} the last of the {whole} I had promised, late" if key in self.broke else \
                    f"paid {w} the last of the {whole} I owed"
                self._add(e.actor, e, text + (f", and gave them {d[g] - d['pays']} {g} more" if d[g] > d["pays"] else ""))
        elif k == "plea":  # contract-3: the asked one's answer, drawn
            if not d["yes"]:
                self._add(d["to"], e, f"{name(e.actor)} asked me for food, and I said no")
            elif d["rule"] == "lend":
                self._count(d["to"], e.actor, "loan")
                self._add(d["to"], e, f"lent {offer_side({'food': T1_FOOD})} to {name(e.actor)}; they owe me "
                                      f"{offer_side({'coin': d['price']})} {due_words(d['due'], TICKS_PER_DAY)}")
        elif k == "deal" and d.get("ok"):
            if d["move"] == "asks_food":  # talk-1's and text-1's yes: the one asked hands n food
                self._count(d["from"], d["to"], "gift")
                self._add(d["from"], e, f"gave {d.get('food', 1)} food to {name(d['to'])}, who asked")
            elif d["move"] == "offer":
                dec = next((evs[p] for p in e.parents if evs[p].kind in ("decided", "mind_decide")), None)
                if dec is None:  # deal-1's gift (Deals._offer_gift): it wants nothing back
                    if offer_empty(d["gets"]):
                        self._count(d["from"], d["to"], "gift")
                        if not d["gives"].get("things"):
                            self._add(d["from"], e, f"gave {offer_side(d['gives'])} to {name(d['to'])}")
                elif offer_empty(dec.data["gives"]) and "later" not in dec.data:  # a met ask, nothing promised
                    self._count(d["to"], d["from"], "gift")
                    self._add(d["to"], e, f"gave {offer_side(dec.data['gets'])} to {name(d['from'])}, who asked")
        elif k == "reply" and d.get("answer") == "no":
            ans = next((evs[p] for p in e.parents if evs[p].kind == "mind_answer"), None)
            deal = (ans.data.get("deal") or {}) if ans is not None else {}
            who = name(d["with"])
            if deal.get("move") == "offer":  # deal-1: the rolled no (acts: the mind's), said to the one who offered
                dec = evs[deal["decided"]]  # (Deals._settle_offer)
                if d.get("apart") or decision(dec) != "no":
                    return
                gw, ww, later = dec.data["gives"], dec.data["gets"], dec.data.get("later")
                if later:
                    g, w = _terms(gw, ww, later)
                    x = f"offered me {g} for {w or 'nothing'}" if g else f"asked me for {w}"
                else:
                    x = f"asked me for {offer_side(ww)}" if offer_empty(gw) else \
                        f"offered me {offer_side(gw)} for {offer_side(ww)}"
                self._add(e.actor, e, f"{who} {x}, and I said no", True)
            elif deal.get("move") == DEAL_MOVE:
                dec = evs[deal["decided"]] if deal.get("decided") is not None else None
                if not d.get("apart") and deal.get("withheld") is None and dec is not None and decision(dec) == "no":
                    self._add(e.actor, e,
                              f"{who} offered me {offer_side(deal['gives'])} for {offer_side(deal['gets'])}, and I said no",
                              True)
            elif deal.get("move") in TALK_MOVES and deal.get("withheld") not in TALK_UNCOUNTED:
                self._add(e.actor, e, f"{who} asked me for food, and I said no" if deal["move"] == "asks_food"
                          else f"{who} asked to buy food from me, and I said no", True)
        elif k in ("kept", "breach", "mended"):
            c = evs[d["contract"]].data["clauses"][d["clause"]]
            if c.get("kind") == "work":  # Engine 158 (F-B): a promise of work hands nothing over (contracts.work_act)
                if k != "kept":
                    self._count(e.actor, d["to"], k)
                due = due_words(self.due.get((d["contract"], d["clause"]), c["due"]), TICKS_PER_DAY)
                return self._add(e.actor, e, work_act(k, c, name(d["to"]), due))
            come, w = c["kind"] == "come", name(d["to"])
            paid = self.paid.get((d["contract"], d["clause"]))  # part B: what gives paid toward it
            rest = {g: v - paid.get(g, 0) for g, v in c["what"].items() if v - paid.get(g, 0) > 0} if paid else None
            if k != "kept":
                self._count(e.actor, d["to"], k)
            if k == "breach":
                self.broke.add((d["contract"], d["clause"]))
            if k != "breach" and paid and not rest:
                return  # a give paid the last of it, and its line says so
            if k == "kept" and paid:
                text = f"handed {w} the rest of the {offer_side(d['gives'])} I owed"
            elif k == "kept":
                text = f"went to find {w}, as I promised" if come else f"handed {w} the {offer_side(d['gives'])} I owed"
            elif k == "breach" and "actor_note" in d:
                text = d["actor_note"]  # the same private cause even after Today clips or folds the note
            elif k == "breach":
                due = self.due.get((d["contract"], d["clause"]), c["due"])
                # plans: a clause with a time says its place and time, not a slot it never fell due at (its due
                # time is an hour after it, and a miss moves both a day on)
                if "confirmed" in evs[d["contract"]].data:  # say-back: an hour, a waking day or bedtime, either home
                    shifted = {**c, "at": c["at"] + due - c["due"], "due": due}
                    due = plan_x(shifted, e.tick, agents=agents)
                else:
                    due = plan_words(c, due - PLAN_WAIT, TICKS_PER_DAY) if "at" in c else due_words(due, TICKS_PER_DAY)
                text = f"didn't go to find {w} as I promised {due}" if come else \
                    f"didn't hand {w} the {offer_side(rest)} I still owed of the {offer_side(d['owed'])} I promised {due}" \
                    if paid else f"didn't hand {w} the {offer_side(d['owed'])} I promised {due}"
            else:
                text = f"went to find {w} as I had promised, late" if come else \
                    f"handed {w} the rest of the {offer_side(d['gives'])} I had promised, late" if paid else \
                    f"handed {w} the {offer_side(d['gives'])} I had promised, late"
            self._add(e.actor, e, text)


def own_lines(acts: list, tick: int) -> list:
    """The lines an answer at `tick` shows of `acts` (one holder's, in log order): those of today and yesterday,
    newest first, up to OWN_SHOWN, then "And N more." for the rest."""
    since = (tick // TICKS_PER_DAY - (OWN_DAYS - 1)) * TICKS_PER_DAY
    mine = []
    for eid, at, text in reversed(acts):
        if at < since:
            break
        mine.append(f"{stamp(at)} {text}")
    return mine[:OWN_SHOWN] + ([f"And {len(mine) - OWN_SHOWN} more."] if len(mine) > OWN_SHOWN else [])


def own_days(acts: list, quiet: set, tick: int) -> list:
    """3a (the `memory` stake's `today`): the own acts of `acts` (one holder's, in log order) of today and yesterday,
    newest first and all of them, each as (its tick, its line "day N HH:MM words", whether it writes the one who did it
    no note: OwnActs.quiet). memory.place_own shows each once, under its own day."""
    since = (tick // TICKS_PER_DAY - (OWN_DAYS - 1)) * TICKS_PER_DAY
    out = []
    for eid, at, text in reversed(acts):
        if at < since:
            break
        out.append((at, f"{stamp(at)} {text}", eid in quiet))
    return out
