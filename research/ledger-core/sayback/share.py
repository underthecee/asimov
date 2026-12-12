"""R4 (say it back; Steering 2026-12-11 14:49Z condition 1): of the promises a reading books to the player, how many
are said back and how many are not, and why not: a line said by either of the two between the reply and the booking
(stale), or the two no longer face to face as it lands (apart, asleep, or the body let go). Played stub worlds of
plans (tests/test_plans.py `played`'s world: a body that says one of plans' lines to someone in reach every fourth
tick, and walks to a place every 37 ticks), so the share depends on that cadence: a player who speaks again within
two ticks of a reply skips more (EVERY: a line every EVERY ticks, 4 by default).

    [EVERY=n] python3 -I research/ledger-core/sayback/share.py [SEED ...]
"""
import collections
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from asiimov import contracts  # noqa: E402
from asiimov.contracts import SAYBACK_TURN, sayback_intervenes  # noqa: E402
from asiimov.claims import COME  # noqa: E402
from asiimov.invariants import Checker  # noqa: E402
from asiimov.params import generate_population  # noqa: E402
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim  # noqa: E402
from test_contracts import stakes  # noqa: E402
from test_plans import SAID_WHEN, Plans  # noqa: E402


class Any(Plans):
    def decide(self, req):
        if req.kind == "vow":  # keyed on the prompt, as test_plans.played's reader
            r = random.Random(req.prompt_hash)
            self.where, self.day, self.time = (r.choice(req.view["vow"][k]) for k in ("where", "day", "time"))
            said = [p for p in contracts.PLAN_PLACES if p in req.view["vow"]["line"]]
            if said and r.random() < .6:
                self.where = said[0]
            when = [w for w in SAID_WHEN if w in req.view["vow"]["line"]]
            if when and r.random() < .6:
                self.day, self.time = SAID_WHEN[when[0]]
        return super().decide(req)


def world(seed, every=4):
    rng = random.Random(seed)
    lines = [f"Meet me {x} {w}." for x in contracts.PLAN_PLACES.values() for w in SAID_WHEN] + ["Come and find me later."]
    pop = generate_population(seed, 30)
    pop["stakes"] = stakes(propose=1, vows=1, plans=1)
    pop["stakes"]["relay"]["come"] = dict(COME)
    sim = Sim(seed, 30, Any(), genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2 - 20)
    ag = sim.state["agents"]
    b = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None
             and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    ck = Checker(sim)
    assert not ck.step([{"kind": "possess", "agent": b}])
    for i in range(3 * TICKS_PER_DAY):
        near = [o["id"] for o in ag if o["id"] != b and sim.reach(ag[b], o) and not o["asleep"]]
        acts = [{"kind": "act", "action": "say", "target": rng.choice(near), "text": rng.choice(lines)}] \
            if near and i % every == 1 % every else \
            [{"kind": "act", "action": "go_to", "place": rng.choice(["woods", "plaza", "market"])}] if i % 37 == 0 else []
        bad = ck.step(acts)
        assert not bad, bad
    sim.finish()
    return sim, b


def count(events, body):
    c = collections.Counter()
    back = {e.data["contract"] for e in events if e.kind == "voiced" and e.data.get("turn") == SAYBACK_TURN}
    for e in events:
        if e.kind != "contract" or e.data.get("with") != body or not ({"vow", "bring"} & set(e.data)):
            continue
        rid = e.data["vow"] if "vow" in e.data else e.data["bring"]
        c["booked"] += 1
        if e.id in back:
            c["said back"] += 1
        elif any(sayback_intervenes(x) and x.actor in (e.actor, body) for x in events[rid + 1:e.id]):
            c["not said: a line in between (stale)"] += 1
        else:
            c["not said: apart, asleep or let go"] += 1
    return c


def main(*seeds):
    total = collections.Counter()
    for s in seeds or ("1", "2", "3"):
        sim, body = world(int(s), int(os.environ.get("EVERY", "4")))
        c = count(sim.events, body)
        total += c
        print(f"seed {s}: {dict(c)}")
    print(f"all: {dict(total)}; said back {total['said back']} of {total['booked']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
