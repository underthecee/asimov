"""two-way, step 1 (plan/interpret-design.md, "What the engine books"; Steering 2026-12-11 06:22Z, point 3): the engine
side of the player's own word, at clock hours. Behind the talk key `twoway` (off by default, outside --sandbox; it
needs `interpret` and the `contracts` stake), a reading of a line the player's body said to a villager that is sure the
line promises, on the speaker's own word, to come or to bring a good (interpret: act `promises`, by `speaker`)
opens a contract the body owes that villager.

Step 2 (talk.sayback, off): read the player's line in the typed round. The engine echoes a promise, a proposed
meeting (both go), or a visit (the listener goes). Only a typed yes to that ask can book it, exactly as heard.
With acts too, a request for a future delivery goes to the villager's private decision instead. Only its yes
books the villager's word. The answer that follows can word that choice but cannot change it.

The engine resolves every slot and checks it against the world:
- the place: a place of the map or either of the two homes, or none named (then it is kept with the villager,
  wherever they are);
- the day: the day word the line says, or, for a bare clock time, its next occurrence (interpret.resolve_day), at
  most the stake's `max_days` on;
- the window it holds: a clock hour holds that hour (`at` to `at` + PLAN_WAIT), in the doer's waking day and, for a
  visit with no place, the villager's; a day with no hour holds that day's waking hours; neither holds G2's window, by
  the doer's bedtime tomorrow.
A come is kept only by being there within its window: at the place, or beside the villager, awake (Contracts.
_contracts_due); an early walk-up is not a kept word. A promise to bring is kept by the player's `settle`, as any word
of its own; one to bring to a place that the body waits out there with the goods, the other never coming, is no fault
of the body's: owed past its hour (`missed`, why "alone", as plans-2b's), handed over when the two next meet, while if
the other came and nothing was handed over by the hour's end it is broken. A slot the world can't hold books nothing,
and is never dropped silently: an `unheld` event says why, and the villager's answers to the body within the hour say
so in their tail (TW_UNHELD), so it can answer in its own words. The same promise said again books nothing new. Nor
does a reading that lands once the hold its line was said under is over (the player let the body go, or took another,
in the two ticks): `unheld`, why `released`, never said, as no act of a hold goes on after its release (the release
fault, 109). The reading of a player's line waits for its reply at its landing tick, as G2's vow reading does
(Interpret._interp_fly): a slow server holds that tick, and never loses the player's word to `late`.
"""
import re

from .contracts import COUNTS, Contracts, PLAN_PLACES, PLAN_WAIT, due_said, due_words
from .facts import Between, comes_owed, unheld_within
from .interpret import (DEAL_ACTS, GOODS as TW_GOODS, NO_PLACE, OFF_LIST, PLACE_WORDS, home, reciprocal_meeting,
                        resolve_day)
from .lexicon import day_carried, home_carried, hours_carried, named_day_rel, place_carried
from .claims import day_number
from .sim_base import ASK_WAIT_TICKS, TICKS_PER_DAY
from .sim_talk import LINE_ATTEMPTS, is_price_inquiry, is_trade_payment

TW_WINDOWS = ("hour", "day", "soon")  # a clause's window: a clock hour, a day's waking hours, or G2's
TW_DAYS = {"today": 0, "tomorrow": 1, "day after tomorrow": 2}
TW_WHY = {"unsure": None, "terms": None, "shape": None, "request": None, "busy": None, "duplicate": None,
          "repayment": None,
          "place": "the place they named isn't one in the village",
          "day": "that day is too far off to hold them to",
          "past": "that hour has already passed",
          "late": "it is too late in the day for it",
          "asleep": "they are asleep at that hour",
          "away": "you are asleep at that hour",
          "count": "it is more than anyone can be held to",
          "goods": None,  # a good no promise holds yet: logged, never said (nothing in the world says why)
          "released": None}  # the hold the line was said under ended before its reading landed: logged, never said
# (no one holds the body to be told; the release fault, 109: nothing a hold's act starts goes on after its release)
TW_UNHELD = (" That visit or promise with {who} holds nothing ({why}); do not agree or promise to meet "
             "or bring anything.")
_UNHELD_SLOT = (" No promise or meeting holds from that line; tell them plainly you cannot hold them to it, "
                "and do not accept it or say you expect or will wait for it.")
UNHELD_ANSWER = {
    "request": " That request or trade cannot be settled from those words alone; nothing changes hands and no deal or promise was made. You did NOT hand over any food, coin, or goods (regardless of anything said earlier): say plainly that nothing changed hands, and do not claim a trade or handover happened, or say you are handing anything over, lending, or agreeing to a deal. If they asked to buy, sell, or trade more than one kind of item at once, tell them to settle one item at a time.",
    "goods": " No promise for that item was recorded; nothing changes hands and do not promise to bring it.",
    "terms": " No visit or meeting was scheduled from that line; do not agree to meet, promise to come, or claim a meeting is set.",
    "unsure": " Nothing binding was recorded from that line; nothing changes hands and no deal or new promise was made. You did NOT hand over any food, coin, or goods: tell them nothing is set yet, and do not accept a promise, say you will wait for it, or say you are handing anything over, lending, or agreeing to a deal.",
    "shape": (
        " Nothing binding was recorded from that line; nothing changes hands and no deal or promise was made."
        " Tell them plainly nothing is set yet: do not agree to a trade, accept a promise, say you will wait for it,"
        " or hand anything over; settle priced trades now in person, or state a simple delivery or meeting with a clear time and place."
    ),
    "busy": " Nothing could be booked or agreed right now; nothing changes hands and no deal or new promise was made. Do not agree to a trade, accept a future promise, say you will wait for it, or say you are handing anything over.",
    "repayment": " No new promise was recorded from that line; nothing changed hands. Do not claim a debt was paid, or agree to a new deal or promise.",
    "duplicate": " That promise already stands between you; no new promise was added.",
    "place": _UNHELD_SLOT,
    "day": _UNHELD_SLOT,
    "past": _UNHELD_SLOT,
    "late": _UNHELD_SLOT,
    "asleep": _UNHELD_SLOT,
    "away": _UNHELD_SLOT,
    "count": _UNHELD_SLOT,
}
HOUR_TICKS = TICKS_PER_DAY // 24
REPAYMENT = re.compile(r"\b(?:repay(?:ing)?|pay(?:ing)?\s+(?:\w+\s+){0,3}back|i\s+(?:owe|borrowed)|settle\s+up)\b", re.I)
REVERSE_ASK = re.compile(r"^\s*(?:(?:can|could|will|would)\s+(?:you|u)\s+)?(?:please\s+)?"
                         r"(?:bring|give|lend|send|pass|drop|spare)\s+(?:me|us)\b", re.I)


def tw_anchor(read: dict, text: str, speaker: str, listener: str, hour_now: int, day_now: int | None = None) -> tuple:
    """R3 (core 2, slots anchored in the words; Steering 2026-12-11 13:33Z): a reading's slots as two-way holds them,
    and those it dropped (`unsaid`). A place, a day or an hour that the line `text` doesn't carry (asiimov/lexicon)
    falls to unset, "not said": no place is kept with the other person wherever they are, and no day or hour widens
    the window to the day's waking hours or to G2's. Only ever a veto: nothing a reading left unset is filled, and a
    place not on the list stays one (it holds nothing). `speaker`, `listener`: the two names, whose homes the
    reading may name; `hour_now`: the clock's hour as the line was said, for "now"; `day_now`: its day as the clock
    names it, for "on Day 2"."""
    held, unsaid, where = dict(read), [], read["where"]
    key = next((k for k, v in PLACE_WORDS.items() if v == where), None)
    if (key is not None and not place_carried(key, text)) \
            or (where == home(speaker) and not home_carried("speaker", text, speaker)) \
            or (where == home(listener) and where != home(speaker) and not home_carried("listener", text, listener)):
        held["where"] = NO_PLACE
        unsaid.append("where")
    if read["day"] == "another day":
        rel = named_day_rel(text, day_now)
        if rel is not None:
            held["day"] = rel
    if held["day"] != NO_PLACE and not day_carried(held["day"], text, day_now):
        held["day"] = NO_PLACE
        unsaid.append("day")
    if read["hour"] != NO_PLACE and int(read["hour"]) not in hours_carried(text, hour_now):
        held["hour"] = NO_PLACE
        unsaid.append("hour")
    return held, unsaid


def _bed_for(a: dict, now: int, free_id: int | None = None) -> int | None:
    """`a`'s bedtime for `now`, advancing a free-held body's past bedtime by whole days (as Sim._bed_tick)."""
    bed = a["sleep_tick"]
    if bed is not None and free_id is not None and a.get("id") == free_id and bed <= now:
        bed += ((now - bed) // TICKS_PER_DAY + 1) * TICKS_PER_DAY
    return bed


def tw_slots(o: dict, w: dict, read: dict, filed: int, now: int, places: dict, max_days: int, meeting=False,
             free_id: int | None = None):
    """The promise's place, window start, due tick and window kind as the world holds them, or why it can't
    (a key of TW_WHY). `filed`: the tick the line was said, whose day and hour the line's words count from."""
    where, place = read["where"], None
    if where == OFF_LIST or (meeting and where == NO_PLACE):
        return "place"
    if where != NO_PLACE:
        named = {PLACE_WORDS[k]: k for k in PLACE_WORDS if k in places}
        named.update({home(o["name"]): o["home"], home(w["name"]): w["home"]})
        place = named.get(where)
        if place is None or place not in places:
            return "place"
    day = resolve_day(read["day"], read["hour"], (filed % TICKS_PER_DAY) // HOUR_TICKS)
    if day == "another day" or TW_DAYS.get(day, 0) > max_days:
        return "day"
    today = filed // TICKS_PER_DAY
    if read["hour"] != NO_PLACE:  # a clock hour: that hour, kept only within it
        at = (today + TW_DAYS[day]) * TICKS_PER_DAY + int(read["hour"]) * HOUR_TICKS
        if at + PLAN_WAIT <= now:
            return "past"
        if not _awake(o, at, place, now, places, free_id=free_id):
            return "asleep"
        if (meeting or place is None) and not _awake(w, at, place, now, places, free_id=free_id):
            return "away"
        return place, at, at + PLAN_WAIT, "hour"
    if day != NO_PLACE:  # a day with no hour: its waking hours, there (Steering 2026-12-11 06:22Z, rule 3)
        lo, hi = tw_span(o, today + TW_DAYS[day], place, now, places, free_id=free_id)
        if meeting or place is None:
            wl, wh = tw_span(w, today + TW_DAYS[day], place, now, places, free_id=free_id)
            lo, hi = max(lo, wl), min(hi, wh)
        if hi - lo < PLAN_WAIT:
            return "late" if TW_DAYS[day] == 0 else "asleep"
        return place, lo, hi, "day"
    if meeting:
        return "terms"
    # no day and no hour: G2's window, by the doer's bedtime tomorrow (contracts._vow_made)
    bed = _bed_for(o, now, free_id)
    due = (bed if bed is not None else now) + TICKS_PER_DAY
    while due - filed < TICKS_PER_DAY:
        due += TICKS_PER_DAY
    return place, now, due, "soon"


def _awake(a, at, place, now, places, free_id: int | None = None):
    if at // TICKS_PER_DAY == now // TICKS_PER_DAY:
        bed = _bed_for(a, now, free_id)
        return bed is None or at + PLAN_WAIT <= bed
    lo, hi = tw_span(a, at // TICKS_PER_DAY, place, now, places, free_id=free_id)
    return lo <= at and at + PLAN_WAIT <= hi


def tw_span(a: dict, day: int, place: str | None, now: int, places: dict, free_id: int | None = None) -> tuple[int, int]:
    """The ticks of `day` that `a` is surely up for and can be at `place` in: today, from now to its bedtime; a
    later day, as plans-1 reckons one (Contracts._plan_awake): after the latest it wakes and the walk from
    home, before the earliest it goes to bed."""
    from .sim import VILLAGE_WAKE_MIN
    from .worldmap import travel_ticks
    if day == now // TICKS_PER_DAY:
        bed = _bed_for(a, now, free_id)
        return now, (bed if not a["asleep"] and bed is not None else now)
    r = a["rhythm"]
    wake = VILLAGE_WAKE_MIN + r["chronotype_min"]
    walk = travel_ticks(places[a["home"]]["anchor"], places[place]["anchor"]) if place else 0
    up = (wake + r["jitter_max_min"]) // 10 + 2 + walk
    down = (wake - r["jitter_max_min"]) // 10 + (1440 - r["sleep_need_min"]) // 10
    return day * TICKS_PER_DAY + up, day * TICKS_PER_DAY + down


def tw_waking_hours(o: dict, w: dict, place: str | None, day_num: int, now: int, places: dict,
                    both: bool = False, free_id: int | None = None) -> list[int]:
    """Clock hours (0..23) on `day_num` that pass tw_slots for `o` (and `w` when `both` or `place is None`),
    with at least one tick left when the listener's answer lands."""
    base = day_num * TICKS_PER_DAY
    return [h for h in range(24)
            if base + h * HOUR_TICKS + PLAN_WAIT > now + 1
            and _awake(o, base + h * HOUR_TICKS, place, now, places, free_id=free_id)
            and (not (both or place is None) or _awake(w, base + h * HOUR_TICKS, place, now, places, free_id=free_id))]


def tw_sleep_clash(villager: dict, player: dict, read: dict, text: str, filed: int, now: int,
                   places: dict, why: str, meeting: bool = False, free_id: int | None = None) -> dict | None:
    """When a proposed visit/meeting hour clashes with sleep, return the asked hour/day and valid waking range,
    or None when no clock hour was anchored or no waking hour remains on that day."""
    hour_now = (filed % TICKS_PER_DAY) // HOUR_TICKS
    held, _ = tw_anchor(read, text, player["name"], villager["name"], hour_now, day_number(filed, TICKS_PER_DAY))
    if held["hour"] == NO_PLACE:
        return None
    where, place = held["where"], None
    if where != NO_PLACE:
        named = {PLACE_WORDS[k]: k for k in PLACE_WORDS if k in places}
        named.update({home(villager["name"]): villager["home"], home(player["name"]): player["home"]})
        place = named.get(where)
        if place is None or place not in places:
            return None
    day = resolve_day(held["day"], held["hour"], hour_now)
    if day not in TW_DAYS:
        return None
    hours = tw_waking_hours(villager, player, place, filed // TICKS_PER_DAY + TW_DAYS[day],
                            now, places, both=meeting, free_id=free_id)
    if not hours:
        return None
    return {"why": why, "day": day, "hour": int(held["hour"]), "earliest": hours[0], "latest": hours[-1]}


def tw_untimed_meeting(villager: dict, player: dict, read: dict, text: str, filed: int, now: int,
                       places: dict, free_id: int | None = None) -> dict | None:
    """When a co-visit/meeting names a valid village place without day/hour, return its place words and valid waking hours."""
    hour_now = (filed % TICKS_PER_DAY) // HOUR_TICKS
    held, unsaid = tw_anchor(read, text, player["name"], villager["name"], hour_now, day_number(filed, TICKS_PER_DAY))
    if unsaid or held["where"] in (NO_PLACE, OFF_LIST) or held["day"] != NO_PLACE or held["hour"] != NO_PLACE:
        return None
    named = {PLACE_WORDS[k]: k for k in PLACE_WORDS if k in places}
    named.update({home(villager["name"]): villager["home"], home(player["name"]): player["home"]})
    place = named.get(held["where"])
    if place is None or place not in places:
        return None
    today_num = filed // TICKS_PER_DAY
    hours = [h for h in tw_waking_hours(villager, player, place, today_num, now, places, both=False, free_id=free_id)
             if (today_num * TICKS_PER_DAY + h * HOUR_TICKS + PLAN_WAIT) - now >= PLAN_WAIT + 1]
    if hours:
        day = "today"
    else:
        hours = tw_waking_hours(villager, player, place, today_num + 1, now, places, both=False, free_id=free_id)
        if not hours:
            return None
        day = "tomorrow"
    return {"where": held["where"], "day": day, "now_hour": hours[0], "earliest": hours[0], "latest": hours[-1]}


def tw_clause(o, w, kind, side, slots, now, where, confirm=True):
    place, at, due, window = slots
    clause = {"by": o["id"], "to": w["id"], "kind": kind, "what": side, "due": due, "state": "open",
              "event": None, "at": at, "tw": window, **({"place": place} if place else {}),
              **({"parted": 0} if kind == "come" and place is None and at <= now else {})}
    if confirm and place == o["home"] == w["home"]:
        # Family members can share the same map key. Keep whose home the line actually named.
        clause["owner"] = o["id"] if where == home(o["name"]) else w["id"]
    return clause


def tw_draft(speaker, listener, read, text, filed, now, places, cfg, confirm, goods=COUNTS, unified=False,
             free_id: int | None = None):
    """Derive the exact clause(s) or an unheld reason from the reading and world at filing.
    A meeting uses plans-2a's order: the villager goes first and the player's half follows it."""
    what = read["what"]
    meeting = confirm and reciprocal_meeting(read)
    proposal = meeting or (read["act"] == "proposes" and read["by"] == "listener"
                           and (what == "visit" or (unified and what in TW_GOODS)))
    if confirm and (read["answer"] != "none" or
                    (not proposal and (read["act"] != "promises" or read["by"] != "speaker" or what == "meeting")) or
                    (what in ("visit", "meeting") and read["count"] != "1")):
        return "shape", {}
    o, w = (listener, speaker) if proposal else (speaker, listener)
    if what in ("visit", "meeting"):
        kind, side = "come", {}
    elif what in TW_GOODS and what in goods:
        if read["count"] == "all" or int(read["count"]) > cfg.get("max_" + what, 3):
            return "count", {}
        kind, side = "hand", {what: int(read["count"])}
    else:
        return "goods", {}
    hour_now = (filed % TICKS_PER_DAY) // HOUR_TICKS
    held, unsaid = tw_anchor(read, text, speaker["name"], listener["name"],
                             hour_now, day_number(filed, TICKS_PER_DAY))
    r3 = {"unsaid": unsaid} if unsaid else {}
    # A bare clock hour ("at dusk") resolves to its next occurrence; dropping a redundant day word
    # that equals resolve_day(not said, hour, hour_now) does not shift the requested slot.
    bad_unsaid = [k for k in unsaid if not (
        k == "day" and held["hour"] != NO_PLACE and resolve_day(NO_PLACE, held["hour"], hour_now) == read["day"])]
    if proposal and bad_unsaid:
        return "place" if "where" in bad_unsaid else "terms", r3
    slots = tw_slots(o, w, held, filed, now, places, cfg["max_days"], meeting, free_id=free_id)
    if isinstance(slots, str):
        if proposal and slots in ("asleep", "away"):
            slots = "away" if slots == "asleep" else "asleep"
        return slots, r3
    clause = tw_clause(o, w, kind, side, slots, now, held["where"], confirm)
    clauses = [clause]
    if meeting:
        clauses.append({**clause, "by": w["id"], "to": o["id"], "mine": 1})
    return clauses, r3


def tw_question(clause: dict, now: int, agents: list | dict, proposal=False, meeting=False) -> str:
    """Only the resolved terms, in the same words as the ledger."""
    action = "we should meet" if meeting else "I should come and see you" if proposal else \
        "you'll " + Contracts._plan_verb(clause, "me")
    return f"Do you mean {action} {tw_x(clause, now, agents, True)}?"


class TwoWay:
    def _twoway(self) -> bool:
        return bool(self._talk_params().get("twoway")) and self._contract_params() is not None

    def _tw_span(self, a: dict, day: int, place: str | None) -> tuple[int, int]:
        return tw_span(a, day, place, self.state["tick"], self.map["places"],
                       free_id=a["id"] if self._free(a) else None)

    def _tw_land(self, v: dict, read: dict | None, rid: int, filed: int, sale: bool = False):
        talk = self._talk_params()
        confirm, unified = talk["sayback"], talk["sayback"] and talk["acts"]
        agents, line, now = self.state["agents"], v["line"], self.state["tick"]
        o, w = agents[v["speaker"]], agents[v["listener"]]
        if confirm:
            if unified:
                if self.state.get("player", {}).get("event") != self._tw_hold(line):
                    return self._tw_unheld(o, w, "released", line, rid)
                if is_price_inquiry(read, self.events[line].data["text"]):
                    return
                if read and read["sure"] == "clear" and read["act"] == "gives":
                    what = read.get("what", "")
                    if what not in self.events[rid].data.get("tapped", ()):
                        owes_what = bool(what and (
                            any(r["clauses"][i]["what"].get(what) for r, i in self._owed(o["id"], w["id"]))
                            or any(self._still_owed(b).get(what) for b in self._unmended(o["id"], w["id"]))
                        ))
                        if is_trade_payment(read, self.events[line].data["text"], owes_what=owes_what):
                            return self._tw_unheld(o, w, "request", line, rid)
                if read and read["sure"] == "clear" and read["act"] in ("asks", "gives", *DEAL_ACTS):
                    return self._interp_act(o, w, rid, line, sale)
            elif self._gift_line(w, line):
                return
            if read is not None and read["act"] not in (
                    ("promises", "proposes", "asks", "gives", *DEAL_ACTS) if unified else ("promises", "proposes")):
                return
            if self._asking(w, o["id"]) or self._apart(w, o) or w["asleep"] or o["asleep"]:
                return self._tw_unheld(o, w, "busy", line, rid) if unified else None
            if not read or read["sure"] == "unsure":
                return self._tw_unheld(o, w, "unsure", line, rid)
        elif not read or read["sure"] != "clear" or read["act"] != "promises" or read["by"] != "speaker" \
                or read["what"] == "nothing":
            return
        if not unified and self.state.get("player", {}).get("event") != self._tw_hold(line):
            return self._tw_unheld(o, w, "released", line, rid)
        text = self.events[line].data["text"]
        own = read["act"] == "promises" and read["by"] == "speaker"
        if own and REPAYMENT.search(text):
            return self._tw_unheld(o, w, "repayment", line, rid)
        if own and REVERSE_ASK.match(text):
            return self._tw_unheld(o, w, "request", line, rid)
        free_id = o["id"] if self._free(o) else None
        clauses, r3 = tw_draft(o, w, read, text, filed, now, self.map["places"],
                               self._contract_params(), confirm, self._counts(), unified, free_id=free_id)
        visit_proposal = ((read["act"] == "proposes" and read["by"] == "listener" and read["what"] == "visit")
                          or reciprocal_meeting(read))
        if isinstance(clauses, str):
            if talk["declare"] and visit_proposal and clauses in ("asleep", "away"):
                clash = tw_sleep_clash(w, o, read, text, filed, now, self.map["places"],
                                       clauses, reciprocal_meeting(read), free_id=free_id)
                if clash is not None:
                    occ = w["occasion"]
                    if not occ or occ.get("event") != line:
                        return self._tw_unheld(o, w, "busy", line, rid)
                    occ.update(come_asked={k: read[k] for k in ("day", "hour", "where")},
                               interpret=rid, sleep_clash=clash)
                    return
            if talk["declare"] and reciprocal_meeting(read) and clauses == "terms":
                untimed = tw_untimed_meeting(w, o, read, text, filed, now, self.map["places"], free_id=free_id)
                if untimed is not None:
                    occ = w["occasion"]
                    if not occ or occ.get("event") != line:
                        return self._tw_unheld(o, w, "busy", line, rid)
                    occ.update(come_asked={k: read[k] for k in ("day", "hour", "where")},
                               interpret=rid, untimed=untimed)
                    return
            return self._tw_unheld(o, w, clauses, line, rid, r3)
        keys = ("by", "kind", "what", "place", "due", "tw")
        for rec in self._between(o["id"], w["id"]):
            if any(c["state"] == "open" and all(c.get(k) == new.get(k) for k in keys)
                   for c in rec["clauses"] for new in clauses):
                if unified:
                    return self._tw_unheld(o, w, "duplicate", line, rid)
                return  # already owed
        # A changed deadline or amount must not reopen a debt. Open two-way words still count as active debt here.
        good = read["what"]
        if own and good in TW_GOODS and (
                any(r["clauses"][i]["what"].get(good) for r, i in self._owed(o["id"], w["id"])) or
                any(self._still_owed(b).get(good) for b in self._unmended(o["id"], w["id"]))):
            return self._tw_unheld(o, w, "repayment", line, rid)
        if not confirm:
            return self._tw_book(clauses, [line, rid], r3)
        clause = clauses[0]
        if talk["declare"] and clause["kind"] == "come" and clause["by"] == w["id"]:
            occ = w["occasion"]
            if not occ or occ.get("event") != line:
                return self._tw_unheld(o, w, "busy", line, rid)
            occ.update(come_asked={k: read[k] for k in ("day", "hour", "where")}, interpret=rid)
            return
        if clause["kind"] == "hand" and clause["by"] == w["id"]:
            occ, act = w["occasion"], self.events[rid].data["act"]
            if not occ or occ.get("event") != line or not act:
                return self._tw_unheld(o, w, "busy", line, rid)
            # No immediate food limit or cached food decision applies to a promise for these exact terms.
            facts = [int(o["inv"]["food"] > 0), int(o["needs"]["hunger"] >= talk["hungry_at"])]
            data = {"with": o["id"], "move": "asks_later", "facts": facts}
            if talk["think"]:
                data["think"] = talk["think"]

            def commit(did, out):
                yes = (out or {}).get("answer") == "yes" and self.events[did].mind["finish_reason"] not in (
                    "error", "late", "length")
                occ.update(bring="yes" if yes else "no", decision=did)
                if yes and talk["declare"] and int(act["count"]) >= 2:
                    occ["draft"] = {"clause": clause, "r3": r3}
                elif yes:
                    self._tw_book(clauses, [line, rid, did], r3, proposed=1)

            if not self._act_decide(w, o, act, [line, rid], data, facts, commit, LINE_ATTEMPTS):
                return self._tw_unheld(o, w, "busy", line, rid)
            return
        question = tw_question(clause, now, agents, read["act"] == "proposes", len(clauses) == 2)
        reply = self._tw_reply(w, o, line, rid, question)
        until = min(clause["due"], now + ASK_WAIT_TICKS)
        terms = {"clauses": clauses} if len(clauses) == 2 else {"clause": clause}
        ask = self._emit("ask", "rule", w["id"], {"action": "sayback", "to": o["id"], "question": question,
                                                   **terms, "until": until, **r3}, [line, rid, reply])
        self.state["player"].setdefault("asks", []).append(
            {"asker": w["id"], "action": "sayback", "event": ask, "until": until})
        if self._halted(w):
            self._halt(w, ASK_WAIT_TICKS, [ask])

    def _tw_reply(self, w: dict, o: dict, line: int, cause: int, question: str) -> int:
        """The engine supplies this reply, including both memories, instead of a second answer next tick."""
        reply = self._reply(w, {"who": o["id"], "event": line}, cause, {"says": question})
        if (w["occasion"] or {}).get("event") == line:
            w["occasion"] = None
        return reply

    def _tw_finish(self, q: dict, cite: list) -> int:
        """A standing question ends here. No chip, timeout, release or nature roll can confirm it."""
        ask = self.events[q["event"]]
        line, rid, _ = ask.parents
        o, w = (self.state["agents"][i] for i in (ask.data["to"], ask.actor))
        answer = self.events[cite[1]] if len(cite) > 1 else None
        typed = answer is not None and answer.kind == "mind_yesno" and answer.data["ask"] == ask.id
        ok = (typed and answer.mind["finish_reason"] not in ("error", "late", "length")
              and self.state["player"]["event"] == self._tw_hold(line) and self._near(o, w)
              and not o["asleep"] and not w["asleep"] and self.state["tick"] < ask.data["until"])
        yes = typed and answer.data["read"] == "yes"
        if ok and yes:
            r3 = {"unsaid": ask.data["unsaid"]} if "unsaid" in ask.data else {}
            draft = ask.data["clauses"] if "clauses" in ask.data else [ask.data["clause"]]
            result = self._tw_book([dict(c) for c in draft], [line, rid, *cite], r3, confirmed=answer.id)
        else:
            closure = "declined" if ok else "expired" if self.state["tick"] >= q["until"] else "dropped"
            result = self._emit("sayback_closed", "rule", w["id"], {"why": closure}, cite)
        if typed:
            return self._receipt(o, answer.id, "agree" if yes else "decline", ok,
                                 ("said yes" if yes else "said no") if ok else "no ask",
                                 extra={"to": w["id"]}, parents=[result])
        return result

    def _tw_book(self, clauses: list, parents: list, r3: dict, **consent) -> int:
        line, rid = parents[:2]
        clause = clauses[0]
        o, w = (self.state["agents"][clause[k]] for k in ("by", "to"))
        cid = self._emit("contract", "rule", o["id"], {"parties": [o["id"], w["id"]], "with": w["id"],
                                                       "clauses": clauses, "twoway": rid, **consent,
                                                       "said": self.events[line].data["text"], **r3}, parents)
        self.state.setdefault("contracts", {"open": []})["open"].append(
            {"id": cid, "made": self.state["tick"], "parties": [o["id"], w["id"]], "clauses": clauses})
        x = self._plan_x(clause)
        if len(clauses) == 2:
            for a, b in ((o, w), (w, o)):
                self._note(a["id"], f"agreed with {b['name']} to meet {x}")
        else:
            self._note(o["id"], f"promised {w['name']} to {self._plan_verb(clause, 'them')} {x}")
            self._note(w["id"], f"{o['name']} promised to {self._plan_verb(clause, 'me')} {x}")
        return cid

    def _tw_hold(self, line: int) -> int:
        """The possess the player's line `line` was said under: its `said` cites the act, and the act its hold."""
        return self.events[self.events[line].parents[0]].parents[0]

    def _tw_unheld(self, o: dict, w: dict, why: str, line: int, rid: int, r3: dict | None = None):
        """The promise holds nothing, and the log says why. One the villager can be told of is said in its answers
        to the body for the hour after (_tw_unheld_said). `r3`: what R3 dropped from the reading, as on a contract."""
        eid = self._emit("unheld", "rule", o["id"], {"to": w["id"], "why": why, "line": line, **(r3 or {})}, [line, rid])
        reading = self.events[rid].data
        rd = reading["read"]
        if "act" in reading and rd.get("act") == "proposes" and rd["by"] == "listener" and rd["what"] in TW_GOODS:
            if (w["occasion"] or {}).get("event") == line:
                w["occasion"].update(bring="unheld", decision=eid)
            return
        if "act" in reading and why != "released" and (w["occasion"] or {}).get("event") == line:
            w["occasion"].update(unheld=why, unheld_event=eid)
        if TW_WHY[why]:
            held = self.state.setdefault("contracts", {"open": []}).setdefault("unheld", [])
            held.append({"by": o["id"], "to": w["id"], "why": why, "tick": self.state["tick"], "event": eid})

    def _tw_unheld_said(self, f: Between, a: dict, sp: dict) -> list[str]:
        """The tail's lines for `sp`'s promises to `a` that held nothing, within the hour."""
        return [TW_UNHELD.format(who=sp["name"], why=TW_WHY[u.why]).strip()
                for u in unheld_within(f, sp["id"], a["id"], PLAN_WAIT)]

    def _tw_due(self):
        """Close separated drafts and forget unheld notices after an hour."""
        player = self.state.get("player", {})
        for q in list(player.get("asks", [])):
            if q["action"] == "sayback":
                a, b = (self.state["agents"][i] for i in (player["agent"], q["asker"]))
                if a["asleep"] or b["asleep"] or not self._near(a, b):
                    self._settle_ask(q, None)
        held = self.state.get("contracts", {}).get("unheld")
        if held:
            keep = [u for u in held if self.state["tick"] - u["tick"] <= PLAN_WAIT]
            if keep:
                self.state["contracts"]["unheld"] = keep
            else:
                del self.state["contracts"]["unheld"]

    def _tw_comes(self, f: Between, by: dict, to: dict) -> list[str]:
        """The tail's lines for the comes `by` owes `to` on its own word: "X promised to come and see you at 15:00
        tomorrow." (A promise to bring is said as what is owed: Contracts._owed_said.)"""
        return [f"{by['name']} promised to {self._plan_verb(c.terms, 'you')} {self._plan_x(c.terms, True)}."
                for c in comes_owed(f, by["id"], to["id"]) if c.tw]

    def _tw_x(self, c: dict, said: bool) -> str:
        """A two-way clause's place and window in words (tw_x)."""
        return tw_x(c, self.state["tick"], self.state["agents"], said)


def tw_x(c: dict, now: int, agents: list | dict | None, said: bool) -> str:
    """A two-way clause's place and window in words at tick `now`: "at the market at 15:00 tomorrow", "at Rine's home
    on Day 3", "by bedtime tomorrow". Contracts.plan_x words every two-way clause through this, a core memory's
    outcome (memory.core_outcome) too."""
    from .claims import day_name
    place = PLAN_PLACES.get(c.get("place"))
    if place is None and c.get("place") is not None and agents is not None:
        owner = agents[c["owner"]] if "owner" in c else next(
            (agents[i] for i in (c["to"], c["by"]) if agents[i]["home"] == c["place"]), None)
        place = f"at {home(owner['name'])}" if owner is not None else None
    if c["tw"] == "soon":
        when = due_said(c["due"], now, TICKS_PER_DAY) if said else due_words(c["due"], TICKS_PER_DAY)
    else:
        days = c["at"] // TICKS_PER_DAY - now // TICKS_PER_DAY
        day = "today" if said and days == 0 else "tomorrow" if said and days == 1 \
            else f"on {day_name(c['at'], TICKS_PER_DAY)}"
        when = f"at {(c['at'] % TICKS_PER_DAY) // HOUR_TICKS:02d}:00 {day}" if c["tw"] == "hour" else day
    return " ".join(x for x in (place, when) if x)
