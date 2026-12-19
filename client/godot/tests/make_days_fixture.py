"""Write four village days as one inhabitant gets them, from the engine itself, for test_dawn_card.gd and
test_chronicle.gd.

    python client/godot/tests/make_days_fixture.py [client/godot/tests/fixtures/days.json]

A world of 25 stub villagers (seed 1, the default stakes) stepped from tick 0 to past noon of day index 4 (Day 5,
harvest day), watched as villager ME. Each tick's message is asiimov.live's own (LiveRunner.inhabitant_tick: the
events it witnessed, scrubbed, then its view after the tick), kept as
- `events`: every event of those messages, in order, but other villagers' comings and goings that no module here
  reads (DROP: their activity, arrivals, meetings, meals, sleep and waking), to keep the file small;
- `views`: the welcome's view (tick 0), then one row a message, [view tick, place, asleep (0 or 1), coin, food]. A
  view's tick is one past its message's: the view sent with tick 143's events reads tick 144, before that
  midnight's tithe is stepped.
Beside them, the truths the client tests compare against, each read off the engine's own state or log:
- purse: the coin the villager holds (its `inv`) before each day's first tick and after its last (after the last
  tick stepped, for the day the run ends in);
- tithe: per day, what Economy._tithe took from it at that day's midnight, and the event's id;
- made / sold: per day, the food its own `produce` and `sell` events name;
- stock: the order Economy._stock_for_winter wrote it on harvest day (the custom the dawn card names).
Run from anywhere; it imports the repo's engine.
"""
import json
import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
from asiimov import inhabitant, live  # noqa: E402
from asiimov.minds import StubMind  # noqa: E402
from asiimov.sim import ENGINE_VERSION, TICKS_PER_DAY, Sim  # noqa: E402

SEED, AGENTS = 1, 25
ME = 15                              # a farmer: works the field, sells at the market, pays the tithe each midnight
DAYS = 4                             # day indexes 0 to 3 whole, then day 4 (harvest day) past its noon order
END = DAYS * TICKS_PER_DAY + 80      # 13:20 on harvest day
DROP = ("activity", "arrive", "meet", "eat", "sleep", "wake", "halt")  # of other villagers' events only


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "fixtures", "days.json")
    sim = Sim(SEED, AGENTS, StubMind())
    runner = SimpleNamespace(sim=sim, progress={})  # LiveRunner.inhabitant_tick reads only its sim and view cache
    world = {k: v for k, v in inhabitant.welcome_world(sim, ME).items() if k != "map"}
    world["year"] = dict(sim.state["stakes"]["year"])  # as 03 §3.2 proposes the welcome sends them
    world["tithe"] = {k: sim.state["stakes"]["tithe"][k] for k in ("rate_pct", "free")}
    a = sim.state["agents"][ME]
    events, purse, dropped = [], {}, 0
    v0 = inhabitant.view(sim, ME)  # the welcome's
    views = [[v0["tick"], v0["place"], int(bool(v0["asleep"])), v0["coin"], v0["food"]]]
    while sim.state["tick"] < END:
        tick, n0 = sim.state["tick"], len(sim.events)
        day, at = divmod(tick, TICKS_PER_DAY)
        if at == 0:
            purse[str(day)] = {"start": a["inv"]["coin"]}
        sim.step([])
        m = live.LiveRunner.inhabitant_tick(runner, tick, live.event_dicts(sim.events[n0:]), ME)
        for e in m["events"]:
            if e["actor"] != ME and e["kind"] in DROP:
                dropped += 1
            else:
                events.append(e)
        v = m["view"]
        assert v["tick"] == tick + 1, (tick, v["tick"])
        views.append([v["tick"], v["place"], int(bool(v["asleep"])), v["coin"], v["food"]])
        if at == TICKS_PER_DAY - 1 or sim.state["tick"] == END:
            purse[str(day)]["end"] = a["inv"]["coin"]
    tithe, made, sold, stock = {}, {}, {}, {}
    for e in sim.events:
        if e.actor != ME:
            continue
        day = str(e.tick // TICKS_PER_DAY)
        if e.kind == "tithe":
            assert e.tick % TICKS_PER_DAY == 0 and day not in tithe, e
            tithe[day] = {"coin": e.data["coin"], "event": e.id}
        elif e.kind == "produce":
            assert set(e.data) == {"food"}, e  # a farmer's work makes food (no goods in the default stakes)
            made[day] = made.get(day, 0) + e.data["food"]
        elif e.kind == "sell":
            sold[day] = sold.get(day, 0) + e.data["food"]
        elif e.kind == "stock":
            stock[day] = {"order": e.data["order"], "winter_days": e.data["winter_days"], "event": e.id}
    # the premises the tests rest on: a tithe each midnight, work and sales each day, and harvest day's order
    assert sorted(tithe) == [str(d) for d in range(1, DAYS + 1)], tithe
    assert sorted(made) == sorted(sold) == [str(d) for d in range(DAYS + 1)], (made, sold)
    assert list(stock) == [str(DAYS)], stock
    fixture = {"engine_version": ENGINE_VERSION, "ticks_per_day": TICKS_PER_DAY, "seed": SEED, "agents": AGENTS,
               "me": ME, "end": END, "dropped": dropped, "world": world, "events": events, "views": views,
               "truth": {"purse": purse, "tithe": tithe, "made": made, "sold": sold, "stock": stock}}
    with open(path, "w") as f:
        json.dump(fixture, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    print(f"days fixture: villager {ME} ({a['role']}) over {len(views) - 1} ticks, {len(events)} events kept "
          f"({dropped} others' comings and goings left out), tithes on days {sorted(int(d) for d in tithe)}, "
          f"harvest order {stock[str(DAYS)]['order']} -> {path}")


if __name__ == "__main__":
    main()
