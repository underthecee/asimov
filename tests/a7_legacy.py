"""Engine 135 oracle: do not edit; delete in Stage 3.

Original renderers with self renamed to sim and calls between them routed to these copies.
"""
from asiimov.contracts import HELD_NO, HELD_NO_OWING, OWED_TO, OWE_CLAIMED, OWE_NOTHING, OWE_SETTLED, PROMISES_SHOWN, STANDS
from asiimov.sim_base import offer_side
from asiimov.sim_interpret import ASK_FOOD, GOODS, YESNO_ASKS
from asiimov.sim_living import NO_OPEN
from asiimov.sim_talk import SELL_TO
from asiimov.sim_twoway import PLAN_WAIT, TW_UNHELD, TW_WHY


def legacy_owed_said(sim, by: int, to: int) -> list:
    """What `by` owes `to` under open clauses, each as it is said: "5 coin by noon tomorrow". A clause that
    kept missing has no due time left: it is handed over "when you next meet"."""
    from asiimov.sim import offer_side
    return [f"{offer_side(r['clauses'][i]['what'])} "
            + ("when you next meet" if r["clauses"][i].get("owed") else sim._plan_x(r["clauses"][i], True))
            for r, i in sim._owed(by, to) if r["clauses"][i]["kind"] != "come"]  # G2: H3's field says a come


def legacy_own_promises(sim, a: dict) -> list | None:
    """own-promises (Steering 2026-12-08 08:15Z, after the real-minds rerun on 78): the lines of an answer's
    "# My promises" section, what `a` itself owes anyone under open clauses and the words it broke to anyone and
    hasn't made good, newest first, up to PROMISES_SHOWN, in contract-1's words; empty where there is none, and
    the prompt then has no section (Steering 08:46Z: no new engine sentence in every answer, L50). None in a
    world without promises. The answer's tail states only what the listener and the speaker
    owe each other, so "Do you owe anyone anything?" got "no" beside a clause open to someone else (2 of the
    rerun's misses). No reading of the line."""
    from asiimov.sim import offer_side
    if sim._contract_params() is None:
        return None
    agents, items = sim.state["agents"], []
    for r, i in sim._owed(a["id"]):
        c, w = r["clauses"][i], agents[r["clauses"][i]["to"]]["name"]
        due = "when we next meet" if c.get("owed") else sim._due(c["due"], said=True)
        items.append((r["id"], f"I promised to {sim._plan_verb(c, w)} {sim._plan_x(c, True)}." if "at" in c and not c.get("owed")
                      else f"I promised to come and find {w} {due}." if c["kind"] == "come"
                      else f"I owe {w} {offer_side(c['what'])} {due}."))
    for bid in sim._unmended(a["id"]):  # own-promises-2: every word it broke and hasn't made good, to anyone
        b, w = sim.events[bid], agents[sim.events[bid].data["to"]]
        c = sim.events[b.data["contract"]].data["clauses"][b.data["clause"]]
        due = sim._plan_x(c)
        paid = sim._payments(b.data["contract"], b.data["clause"])  # part B: gives that paid part of it
        left = sim._still_owed(bid) if paid else None
        items.append((bid, f"I broke my word to {w['name']}: I didn't go to find them {due} as I promised, and "
                           "I haven't made good." if c["kind"] == "come" else
                      f"I broke my word to {w['name']}: I didn't hand them the {offer_side(b.data['owed'])} I "
                      f"promised {due}, and I haven't made good." if not paid else
                      f"I broke my word to {w['name']}: I didn't hand them the {offer_side(b.data['owed'])} I "
                      f"promised {due}, and I still owe them {offer_side(left)} of it."))
    items.sort(key=lambda x: -x[0])
    lines = [t for _, t in items[:PROMISES_SHOWN]]
    if len(items) > PROMISES_SHOWN:
        lines.append(f"And {len(items) - PROMISES_SHOWN} more.")
    return lines


def legacy_tail_owed(sim, a: dict, sp: dict, tail: str) -> str:
    """An answer's tail in a world that holds promises: where a clause is open between the two, the record
    line's "you owe them nothing" gives way to what is owed, each way, and to "nothing" said of the side that
    owes nothing. A held no to the speaker's line is then a no to anything beyond what the listener owes them:
    "you won't give them food" beside its own promise of food reads as calling the promise off (the words
    read, 5 of 24). met-truth (realness check 1): nothing says a side owes nothing while it broke its word to
    the other and hasn't made good; that line is dropped, and no words are put in its place. record-lines (c):
    nor does a tail say no promise stands between the two while the speaker's broken word to the listener does;
    it says only that the listener owes nothing. Any other tail is untouched."""
    if sim._contract_params() is None or OWE_NOTHING not in tail:
        return tail
    mine = [f"You owe {sp['name']} {x}." for x in legacy_owed_said(sim, a["id"], sp["id"])]
    theirs = [f"{sp['name']} owes you {x}." for x in legacy_owed_said(sim, sp["id"], a["id"])] + legacy_tw_comes(sim, sp, a)
    unheld = "".join(" " + x for x in legacy_tw_unheld_said(sim, a, sp))  # two-way: and why a promise held nothing
    i_broke, they_broke = sim._wronged(sp, a["id"]), sim._wronged(a, sp["id"])
    if not (mine or theirs):
        if i_broke:
            return tail.replace(OWE_NOTHING, unheld)
        # record-lines (c): "no promise stands between you and them" is false while the speaker's broken word to
        # the listener stands unmended (contract-1d's reason for "no deal stands between us"); the side that owes
        # nothing is said, as below
        return tail.replace(OWE_NOTHING, f" You owe {sp['name']} nothing.{unheld}") if they_broke \
            else tail.replace(OWE_NOTHING, OWE_NOTHING + unheld) if unheld else tail
    if mine:
        tail = tail.replace(HELD_NO, HELD_NO_OWING)
    said = mine + ([STANDS] if mine else [] if i_broke else [f"You owe {sp['name']} nothing."]) \
        + (theirs or ([] if they_broke else [f"{sp['name']} owes you nothing."]))
    return tail.replace(OWE_NOTHING, " " + " ".join(said) + unheld)


def legacy_owe_settled(sim, a: dict, sp: dict, tail: str) -> tuple | None:
    """contract-1c: (the tail, the field) an answer to `sp`'s typed line takes where a reading finds that the line
    claims `a` owes `sp` something; None where no reading is asked: a world without promises, a speaker no player
    holds, or a tail without 55's "you owe them nothing", which is any where a promise is open between the two."""
    if sim._contract_params() is None or not sim._possessed(sp) or OWE_NOTHING not in tail:
        return None
    if sim._owed(a["id"], sp["id"]) or sim._broken_to(sp, a["id"]) is not None:
        return None  # a debt the record holds: never settled as nothing
    if sim._broken_to(a, sp["id"]) is not None:  # contract-1d: nor where the speaker broke its word to the
        return None  # listener and hasn't made good: "no deal stands between us" would be false (third AI session)
    return tail.replace(OWE_NOTHING, OWE_CLAIMED), [OWE_SETTLED[0], OWE_SETTLED[1].format(who=sp["name"])]


def legacy_owed_state(sim, a: dict, sp: dict, tail: str) -> list | None:
    """The field a later talk's answer opens with (OWED_TO): [name, what the speaker owes the listener], where
    the tail states that debt; None anywhere else."""
    if sim._contract_params() is None:
        return None
    owed = legacy_owed_said(sim, sp["id"], a["id"])
    if not owed or any(f"{sp['name']} owes you {x}." not in tail for x in owed):
        return None
    return [OWED_TO, " and ".join(owed)]


def legacy_tw_comes(sim, by: dict, to: dict) -> list[str]:
    """The tail's lines for the comes `by` owes `to` on its own word: "X promised to come and see you at 15:00
    tomorrow." (A promise to bring is said as what is owed: Contracts._owed_said.)"""
    return [f"{by['name']} promised to {sim._plan_verb(r['clauses'][i], 'you')} {sim._plan_x(r['clauses'][i], True)}."
            for r, i in sim._owed(by["id"], to["id"])
            if r["clauses"][i].get("tw") and r["clauses"][i]["kind"] == "come"]


def legacy_tw_unheld_said(sim, a: dict, sp: dict) -> list[str]:
    """The tail's lines for `sp`'s promises to `a` that held nothing, within the hour."""
    tick = sim.state["tick"]
    return [TW_UNHELD.format(who=sp["name"], why=TW_WHY[u["why"]]).strip()
            for u in sim.state.get("contracts", {}).get("unheld", [])
            if u["by"] == sp["id"] and u["to"] == a["id"] and tick - u["tick"] <= PLAN_WAIT]


def legacy_ledger_said(sim, a: dict, o: dict) -> list:
    """What the ledger holds between `a` and `o`, each way, as it is said to `a`: open clauses, words broken and
    not made good, and where there is neither, that nothing is open. Empty in a world without promises."""
    if sim._contract_params() is None:
        return []
    n = o["name"]
    out = [f"{n} owes you {x}." for x in legacy_owed_said(sim, o["id"], a["id"])]
    out += [f"You owe {n} {x}." for x in legacy_owed_said(sim, a["id"], o["id"])]
    out += [f"{n} promised to come and find you {sim._plan_x(r['clauses'][i], True)}." for r, i in sim._owed(o["id"], a["id"])
            if r["clauses"][i]["kind"] == "come"]
    out += [f"You promised to come and find {n} {sim._plan_x(r['clauses'][i], True)}." for r, i in sim._owed(a["id"], o["id"])
            if r["clauses"][i]["kind"] == "come"]
    for by, to in ((o, a), (a, o)):
        for bid in sim._unmended(by["id"], to["id"])[-2:]:
            b = sim.events[bid].data
            if b.get("owed"):  # part B: and what is still owed of it, where gives paid part of it
                out.append(legacy_unpaid_said(sim, n, b["contract"], b["clause"], sim._still_owed(bid), by is a) + ".")
            else:
                out.append(f"{n} promised to come and find you, and did not." if by is o else
                           f"You promised to come and find {n}, and did not.")
    return out or [NO_OPEN.format(who=n)]


def legacy_unpaid_said(sim, n: str, cid: int, i: int, left: dict, mine: bool) -> str:
    """part B (Steering 2026-12-11 15:35Z): a promise of goods not handed over, as said to one of its sides: what
    it promised, and where gives paid part of it, what is still owed of it."""
    terms = sim.events[cid].data["clauses"][i]["what"]
    full = left == {k: v for k, v in terms.items() if v}
    if mine:
        return f"You promised {n} {offer_side(terms)} and have not handed it over" if full else \
            f"You promised {n} {offer_side(terms)} and still owe them {offer_side(left)} of it"
    return f"{n} promised you {offer_side(terms)} and has not handed it over" if full else \
        f"{n} promised you {offer_side(terms)} and still owes you {offer_side(left)} of it"


def legacy_interp_standing(sim, speaker: dict, listener: dict) -> list[str]:
    """What stands between the two as the line is said, in the engine's words (interpret.standing_words): an ask
    or a quote of the villager's standing with the player's body, and every open clause between them."""
    p, items = sim.state.get("player") or {}, []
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
                who=body["name"], price=sim._price())})
    for rec in sim._between(speaker["id"], listener["id"]) if sim._contract_params() is not None else []:
        for c in rec["clauses"]:
            if c["state"] != "open":
                continue
            side = "speaker" if c["by"] == speaker["id"] else "listener"
            slots = sim._interp_slots(c.get("at") if c.get("tw") != "soon" else None,
                                       c["due"] if c["due"] is not None else sim.state["tick"],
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
    return [sim._interp_words(i, speaker["name"], listener["name"]) for i in items]


def legacy_pending_ask_fact(sim, a: dict, sp: dict) -> str:
    """Fact of `a`'s unanswered ask to possessed `sp` for `answer` prompts (never `decide`)."""
    p = sim.state.get("player")
    if p is None or p["agent"] != sp["id"]:
        return ""
    q = next((x for x in p.get("asks", [])
              if x["asker"] == a["id"] and x["action"] != "sayback" and x["until"] > sim.state["tick"]), None)
    if q is None:
        return ""
    act = q["action"]
    if act == "trade":
        return (f" You came to ask {sp['name']} to sell you 1 {q.get('what', 'supplies')} for"
                f" {q.get('price', 1)} coin, and have not yet heard their answer.")
    if act in ("ask_food", "ask_kin"):
        return f" You just asked {sp['name']} for 1 food, and have not yet heard their answer."
    if act == "buy_from":
        return f" You just offered {sp['name']} {sim._price()} coin for 1 food, and have not yet heard their answer."
    if act == SELL_TO:
        return (f" You just offered to sell {sp['name']} 1 food for {q.get('price', sim._price())} coin,"
                " and have not yet heard their answer.")
    return ""


def legacy_come_facts(sim, a: dict, sp: dict) -> str:
    """relay-3b (A): the answer's tail to `sp`, who asked for `a` to come: the draw while it holds, in the hearer's
    turn's own sentence (sim_voice.HEARD_COME)."""
    from asiimov.sim_voice import HEARD_COME
    # G2 (Steering 2026-12-05 15:14Z, L50): only a drawn request says "{asker} asks you": a promise to come the
    # villager made itself (an open `come` clause) opens the answer with H3's field alone (_come_held)
    d = next((d for d in a.get("drawn", []) if d["to"] == sp["id"]), None) if sim._come() is not None else None
    return "" if d is None else HEARD_COME[d["drawn"]].format(asker=sp["name"])
