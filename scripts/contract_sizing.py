"""contract-1's $0 sizing read (plan/contract-1-spec.md): how the promise rules behave on stub minds, before any
parameter is argued over. No model is called and nothing is paid for; every number is the engine's rules and rolls.

Two arms per seed, each a sandbox world with relay-1's and contract-1's stakes and a scripted player:

  word   the player prepays: "the stall's price in coin now for 1 food by the next slot" to whoever is in reach, three
         days long, and owes nothing itself (a held body earns nothing, so its coin bounds how many it makes). Reads the villagers' side: how often nature takes the offer, and how each promise ends
         (kept, broken and why, missed, owed with no due time). A promise a villager meant to keep and held the goods for, and still
         broke, is the engine's fault and is counted on its own line (`meant_and_broke`); so is one it broke for
         want of food it didn't hold when it promised (`couldnt_and_had_none_when_promising`).
  owes   the player takes food on credit on its first afternoon ("1 food now for the price and 2 coin by dusk") and
         never pays.
         Reads the other side: who holds that the player broke its word one and two days on, first-hand and heard,
         and whether credit is then refused. On the third day after, it makes good with everyone it wronged and
         can reach (`settle`), and the read says who then holds "paid late" for "broke their word".

    python scripts/contract_sizing.py [--seeds 1 2 ... 20] [--n 30] [--out FILE]
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from asiimov import contracts  # noqa: E402
from asiimov import sim as S  # noqa: E402
from asiimov.claims import RELAY  # noqa: E402
from asiimov.invariants import Checker, promise_violations  # noqa: E402
from asiimov.minds import StubMind  # noqa: E402
from asiimov.params import generate_population  # noqa: E402
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim  # noqa: E402
from asiimov.things import DEFAULTS as THINGS  # noqa: E402

DAY = TICKS_PER_DAY
START = DAY // 2 - 20


def stakes() -> dict:
    """--sandbox's stakes with relay-1's and contract-1's on top, every parameter at its default."""
    return {**json.loads(json.dumps(S.DEFAULT_STAKES)), "things": json.loads(json.dumps(THINGS)), "hold": dict(S.HOLD),
            "talk": {"typed": 1, "consent": "private"}, "relay": json.loads(json.dumps(RELAY)), "contracts": {}}


def world(seed: int, n: int):
    pop = generate_population(seed, n)
    pop["stakes"] = stakes()
    sim = Sim(seed, n, StubMind(), genesis=pop)
    sim.run_until(START)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck = Checker(sim)
    assert not ck.step([{"kind": "possess", "agent": b}])
    return sim, ck, ag[b]


def slot(tick: int, least: int = contracts.DUE_MIN + 2) -> int:
    """The next due slot far enough off to promise for."""
    d = contracts.next_slot(tick, DAY)
    while d - tick < least:
        d = contracts.next_slot(d, DAY)
    return d


def offer(t: int, give: dict, want: dict, mine: dict, theirs: dict, due: int) -> dict:
    return {"kind": "act", "action": "offer", "target": t, "give": give, "want": want,
            "later": {"give": mine, "want": theirs, "due": due}}


def near(sim, me) -> list:
    return [o["id"] for o in sim.state["agents"] if o["id"] != me["id"] and not o["asleep"] and sim.reach(me, o)]


def play(sim, ck, me, days: int, act, after=None):
    """Step `days` days from now, `act(tick, near) -> list of acts` every third tick, under every invariant.
    `after(events of the tick)` reads the world after each tick; it changes nothing."""
    for i in range(days * DAY):
        acts = act(sim.state["tick"], near(sim, me)) if i % 3 == 0 and not me["asleep"] else []
        n = len(sim.events)
        bad = ck.step(acts)
        assert not bad, bad
        if after is not None:
            after(sim.events[n:])
    assert not promise_violations(sim.events)


def arm_word(seed: int, n: int) -> dict:
    sim, ck, me = world(seed, n)
    b, turn = me["id"], [0]

    def act(tick, here):
        here = [o for o in here if not sim._between(b, o)]
        price = sim._price()
        if not here or me["inv"]["coin"] < price:
            return []
        turn[0] += 1
        return [offer(here[turn[0] % len(here)], {"coin": price}, {}, {}, {"food": 1}, slot(tick))]

    had = {}  # what each promiser held of what it promised, as the promise was made

    def after(evs):
        for e in evs:
            if e.kind == "contract":
                had[e.id] = sim.state["agents"][e.data["with"]]["inv"]["food"]

    play(sim, ck, me, 3, act, after)
    ev = sim.events
    refused = Counter(e.data["why"] for e in ev if e.kind == "receipt" and e.data.get("action") == "offer" and not e.data["ok"])
    decided = [e for e in ev if e.kind == "decided" and e.data.get("later")]
    made = [e for e in ev if e.kind == "contract"]
    ended = {(e.data["contract"], e.data["clause"]): e for e in ev if e.kind in ("kept", "breach")}
    weighed = {(e.data["contract"], e.data["clause"]): e for e in ev if e.kind == "weighed"}
    out = Counter()
    for c in made:
        for i, cl in enumerate(c.data["clauses"]):
            if cl["due"] is None:
                continue
            e, w = ended.get((c.id, i)), weighed.get((c.id, i))
            if e is None:
                out["open_at_end"] += 1
            elif e.kind == "breach":
                out["breach_" + e.data["why"]] += 1
                if e.data["why"] == "couldn't" and had[c.id] < cl["what"].get("food", 0):
                    out["couldnt_and_had_none_when_promising"] += 1
                if w is not None and w.data["keeps"] == 1 and e.data["why"] != "couldn't":
                    out["meant_and_broke"] += 1
            else:
                out[e.kind] += 1
    kept = [e for e in ev if e.kind == "kept"]
    due = {(c.id, i): cl["due"] for c in made for i, cl in enumerate(c.data["clauses"]) if cl["due"] is not None}
    early = sorted(due[(e.data["contract"], e.data["clause"])] - e.tick for e in kept
                   if (e.data["contract"], e.data["clause"]) in due)
    return {"seed": seed, "offers": len([e for e in ev if e.kind == "offered" and e.data.get("later")]),
            "refused": dict(refused), "yes": sum(e.data["answer"] == "yes" for e in decided), "decided": len(decided),
            "mean_limit": sum(e.data["limit"] for e in decided) // max(len(decided), 1),
            "contracts": len(made), "missed": sum(e.kind == "missed" and "why" not in e.data for e in ev),
            "owed_no_due": sum(e.kind == "missed" and e.data["due"] is None for e in ev),
            "missed_sick": sum(e.kind == "missed" and e.data.get("why") == "sick" for e in ev),
            "promised_with_none_in_hand": sum(v < 1 for v in had.values()), **dict(out),
            "keep_limit_mean": sum(w.data["limit"] for w in weighed.values()) // max(len(weighed), 1),
            "kept_ticks_early_median": early[len(early) // 2] if early else None,
            "partners": len({c.data["with"] for c in made})}


def arm_owes(seed: int, n: int) -> dict:
    sim, ck, me = world(seed, n)
    b, key, ag = me["id"], f"broke:{me['id']}", sim.state["agents"]
    price = sim._price()
    cash = credit = 0
    for o in near(sim, me):  # what credit costs at the door: the same 5 coin, in the hand and promised
        cash += sim._offer_roll_limit(ag[o], me, {"coin": price + 2}, {"food": 1})[0]
        credit += sim._offer_roll_limit(ag[o], me, {}, {"food": 1}, {"give": {"coin": price + 2}, "want": {}, "due": slot(START)})[0]
    here = len(near(sim, me))
    first = (START // DAY) * DAY + 108  # dusk of the first day

    asked = set()

    def act(tick, here):
        here = [o for o in here if o not in asked]
        if tick >= first - contracts.DUE_MIN - 2 or not here:
            return []
        asked.add(here[0])
        return [offer(here[0], {}, {"food": 1}, {"coin": price + 2}, {}, first)]

    def holds():
        h = [a for a in ag if key in a["beliefs"]]
        return {"all": len(h), "heard": sum("heard from" in a["beliefs"][key] for a in h)}

    play(sim, ck, me, 1, act)  # to the next day's start tick: every dusk promise has fallen due
    made = [e for e in sim.events if e.kind == "contract"]
    breaches = [e for e in sim.events if e.kind == "breach"]
    at = {0: holds()}
    for d in (1, 2):
        play(sim, ck, me, 1, lambda tick, here: [])
        at[d] = holds()
    wronged = [e.data["to"] for e in breaches]
    again = None
    if wronged:  # asked again for credit, the wronged one's own rule answers
        again = sim._later_limit(me, ag[wronged[0]], {"give": {"coin": 5}, "want": {}, "due": slot(sim.state["tick"])})
    claims = sum(1 for a in ag for c in a.get("claims", []) if c["k"] == "broke" and c["by"] == b)

    def good(tick, here):  # making good: whoever it wronged and can reach, while it has the coin
        owed = [o for o in here if sim._broken_to(ag[o], b) is not None
                and sim._has(me, sim.events[sim._broken_to(ag[o], b)].data["owed"])]
        return [{"kind": "act", "action": "settle", "target": owed[0]}] if owed else []

    def marks():
        late = f"late:{b}"
        return {"broke": holds()["all"], "paid_late": sum(late in a["beliefs"] for a in ag),
                "paid_late_heard": sum("heard from" in a["beliefs"].get(late, "") for a in ag)}

    play(sim, ck, me, 1, good)
    mended = sum(e.kind == "mended" for e in sim.events)
    after = {0: marks()}
    for d in (1, 2):
        play(sim, ck, me, 1, lambda tick, here: [])
        after[d] = marks()
    return {"seed": seed, "price": price, "in_reach_at_start": here,
            "cash_limit_mean": cash // max(here, 1), "credit_limit_mean": credit // max(here, 1),
            "asked": len(asked), "took_on_credit": len(made), "breaches": len(breaches), "why": dict(Counter(e.data["why"] for e in breaches)),
            "cost": sorted({e.data["cost"] for e in breaches}),
            "hold_broke_next_midday": at[0], "hold_broke_plus_1_day": at[1], "hold_broke_plus_2_days": at[2],
            "claims_held_day2": claims, "credit_again": again, "villagers": len(ag) - 1,
            "made_good": mended, "after_good_same_day": after[0], "after_good_plus_1_day": after[1],
            "after_good_plus_2_days": after[2]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(1, 21)))
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    res = {"engine": S.ENGINE_VERSION, "n": args.n, "params": contracts.DEFAULTS,
           "word": [arm_word(s, args.n) for s in args.seeds], "owes": [arm_owes(s, args.n) for s in args.seeds]}
    text = json.dumps(res, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
