"""Work-real plan, sizing at $0 (plan/economy-work-real-plan.md): where coin enters and leaves today's goods world,
and what a unit of each trade's work takes and makes.

    PYTHONPATH=. python coin_flows.py SEED [--days 24] [--agents 100]

Stub minds, no player, the play set's promise stakes with goods + the goods stall + the purse (the stakes of
purse_after.py --purse). Coin: the sum over villagers is read at every emitted event, and the change since the
event before is booked to this event's kind (a receipt's by its action). Movements between villagers net to 0, so
what is left per kind is coin made or unmade. A rule that moves coin after its emit books to the next event's
kind; the kinds' sum is checked against end - start."""
import json, sys
from collections import Counter
from asiimov.claims import COME, HEARSAY, RELAY, VOICE
from asiimov.goods import DEFAULTS, STALL_DEFAULTS
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.sim import DEFAULT_STAKES, HOLD, MEET, TICKS_PER_DAY, WORKPLACE, Sim


def run(seed, days, agents):
    st = json.loads(json.dumps(DEFAULT_STAKES))
    st.update({"hold": dict(HOLD), "meet": dict(MEET), "contracts": {"propose": 1, "vows": 1, "between": 1},
               "relay": {**json.loads(json.dumps(RELAY)), "voice": dict(VOICE), "come": dict(COME),
                         "hearsay": dict(HEARSAY)}})
    st["goods"] = {**json.loads(json.dumps(DEFAULTS)), "stall": dict(STALL_DEFAULTS), "purse": 1}
    sim = Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": st})
    ag = sim.state["agents"]
    total = lambda: sum(a["inv"]["coin"] for a in ag)
    by, last, emit = Counter(), [total()], sim._emit

    def booked(kind, origin, actor, data=None, *a, **k):
        now = total()
        key = kind + (":" + str(data.get("action")) if kind == "receipt" and data else "")
        by[key] += now - last[0]
        last[0] = now
        return emit(kind, origin, actor, data, *a, **k)

    sim._emit = booked
    start = total()
    roles = Counter(a["role"] for a in ag)
    work, units, daily = Counter(), Counter(), []
    n = 0
    while sim.state["tick"] < days * TICKS_PER_DAY:
        if sim.state["tick"] % TICKS_PER_DAY == 0:
            daily.append(total())
        sim.step()
        work.update(a["role"] for a in ag if a["activity"] == "work" and a["role"] in WORKPLACE
                    and a["role"] not in ("child", "elder") and a["place"] == WORKPLACE[a["role"]])
        for e in sim.events[n:]:
            if e.kind == "produce":
                units[ag[e.actor]["role"]] += 1
        n = len(sim.events)
    end = total()
    by["(after the last event)"] += end - last[0]
    adults = [a for a in ag if a["role"] not in ("child", "elder")]
    return {"seed": seed, "days": days, "agents": agents, "roles": dict(roles), "coin_start": start, "coin_end": end,
            "coin_by_day": daily, "chest": sim.state.get("chest"), "market_food": sim.state.get("market_food"),
            "coin_change_by_kind": dict(sorted(((k, v) for k, v in by.items() if v), key=lambda kv: -abs(kv[1]))),
            "check_sum": sum(by.values()) == end - start,
            "work_ticks_by_role": dict(work), "work_units_by_role": dict(units),
            "ticks_per_unit": {r: round(work[r] / units[r], 1) for r in units if units[r]},
            "units_per_worker_day": {r: round(units[r] / roles[r] / days, 2) for r in units},
            "work_hours_per_worker_day": {r: round(work[r] / roles[r] / days / 6, 2) for r in work},
            "coin_per_adult_end": round(end / len(adults), 1),
            "stall": {g: {"stock": s["stock"], "price": s["price"]} for g, s in sim.state.get("goods_stall", {}).items()}}


if __name__ == "__main__":
    arg = sys.argv[1:]
    get = lambda f, d: int(arg[arg.index(f) + 1]) if f in arg else d
    print(json.dumps(run(int(arg[0]), get("--days", 24), get("--agents", 100)), indent=1))
