"""After a cold start (every work good and its wear gone at day 12), the users with their tool in hand at each noon.

    PYTHONPATH=. python research/economy1/cold_hands.py SEED AGENTS POINT_JSON DAYS"""
import sys, json
sys.path[:0] = [".", "research/economy1"]
import balance as B
from asiimov.sim import Sim, TICKS_PER_DAY as TPD
from asiimov.params import generate_population
from asiimov.minds import StubMind
seed, n, point, days = int(sys.argv[1]), int(sys.argv[2]), json.loads(sys.argv[3]), int(sys.argv[4])
sim = Sim(seed, n, StubMind(), genesis={**generate_population(seed, n), "stakes": B.stakes(point)})
ag = sim.state["agents"]; items = sim.state["stakes"]["goods"]["items"]
wg = [g for g, r in items.items() if r["use"] == "work"]
wear = sim.state["stakes"]["goods"]["wear"]
out = []
while sim.state["tick"] < days * TPD:
    t = sim.state["tick"]; d = t // TPD
    if t == 12 * TPD:
        for a in ag:
            for g in wg:
                a["inv"][g] = 0
                if g in a.get("wear", {}): a["wear"][g] = 0
        for g in wg: sim.state["goods_stall"][g]["stock"] = 0
    if t % TPD == 72 and d >= 10:
        row = {}
        for g in sorted(wear):
            us = [a for a in ag if a["role"] in items[g]["users"]]
            row[g] = (sum(a["inv"][g] > 0 for a in us), len(us))
        mk = [a for a in ag if a["role"] == "crafter"]
        out.append((d, row, sum(a["inv"]["wood"] for a in mk), sum(a["inv"]["wood"] > 0 for a in ag if a["role"] == "guard")))
    sim.step([])
pre = out[1][1]
print(f"seed {seed} {n} v {point}: day 11 in hand {pre}")
for g in pre:
    back = next((d for d, row, *_ in out if d >= 12 and row[g][0] * 10 >= pre[g][0] * 9), None)
    half = next((d for d, row, *_ in out if d >= 12 and row[g][0] * 2 >= pre[g][0]), None)
    print(f"  {g}: half back by day {half} ({None if half is None else half - 12} days), nine tenths by day {back} ({None if back is None else back - 12} days)")
print("  by day:", " ".join(f"d{d}:" + "/".join(str(row[g][0]) for g in row) for d, row, *_ in out if d <= 30 or d % 5 == 0))
