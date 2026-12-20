"""Engine 157's ledgers for the keyed tests (test_civic.py, test_standing.py, test_commission.py).

The Checker's coin, food and chest ledgers (asiimov/invariants.py, Checker.after) with the three keys' terms as the
blueprint states them (02-engine-157-blueprint.md §2.5), the granary's own ledger, and the per-event rules of §2.3. Lane
I moves these terms into the Checker; until then the keyed tests hold the engine to them here, every tick. Not a test
module (pytest collects test_*.py only): the keyed tests import it.

    led = KeyLedger(sim)
    led.before(acts); sim.step(acts); bad = led.after()   # [] on a clean tick

It also holds the worlds the three files share: `keyed_world` (a seed-31 core-v2 village with the keys asked for) and
`resumed_matches` (AGENTS.md's resume rule, run on such a world).
"""
import pytest

from asiimov import persist
from asiimov.events import read_jsonl
from asiimov.invariants import STALL_BUYS, STALL_SELLS
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, WORK_WAGE
from asiimov.world import core_v2_stakes

EVERY = 50  # test_persist's: snapshots off the day boundary, so a resume can't lean on day alignment


def keyed_world(out, seed: int = 31, agents: int = 25, mind=None, **keys):
    """A new core-v2 world in `out` with the Engine 157 keys asked for (civic, standing, market_commission), its log
    closed, for a test that steps or pokes the sim itself. Returns the sim."""
    run = persist.start(str(out), seed, agents, mind or StubMind(), **core_v2_stakes(**keys))
    run.log.close()
    return run.sim


def resumed_matches(tmp_path, end: int, crash_at: int, **keys):
    """AGENTS.md's resume rule on a keyed world: run it to `end` through the crash-safe path; run it again with a mind
    that dies at `crash_at` (mid-tick, between snapshots) and resume it. The two logs must be the same bytes, and the
    log replayed from disk must give the run's hash. Returns the uninterrupted run's sim."""
    from test_persist import Dies
    opts = core_v2_stakes(**keys)
    ref = persist.start(str(tmp_path / "ref"), 31, 25, StubMind(), snapshot_every=EVERY, **opts)
    ref.advance(end)
    ref.finish()
    crash = persist.start(str(tmp_path / "b"), 31, 25, Dies(crash_at), snapshot_every=EVERY, **opts)
    with pytest.raises(RuntimeError, match="server gone"):
        crash.advance(end)
    crash.log.close()
    assert crash.sim.state["tick"] < end
    resumed = persist.resume(str(tmp_path / "b"), StubMind(), snapshot_every=EVERY)
    resumed.advance(end)
    resumed.finish()
    assert (tmp_path / "b" / "events.jsonl").read_bytes() == (tmp_path / "ref" / "events.jsonl").read_bytes()
    h = ref.sim.state_hash()
    assert resumed.sim.state_hash() == h == replay(read_jsonl(str(tmp_path / "ref" / "events.jsonl"))).state_hash()
    return ref.sim


def on_duty(sim) -> list[int]:
    """The traders on duty as the plan words it (§3.3), written out here rather than read from the engine's own
    predicate: role trader, awake, at the market, not walking, at work, in its own hours."""
    return [a["id"] for a in sim.state["agents"] if a["role"] == "trader" and not a["asleep"]
            and a["place"] == "market" and a["route"] is None and a["activity"] == "work" and sim._own_hours(a)]


def totals(sim) -> tuple[int, int]:
    """Food (everyone's, the stall's and the granary's) and coin (everyone's), as the Checker's totals with the store."""
    ag = sim.state["agents"]
    return (sum(a["inv"]["food"] for a in ag) + sim.state["market_food"] + sim.state.get("store", {}).get("food", 0),
            sum(a["inv"]["coin"] for a in ag))


class KeyLedger:
    def __init__(self, sim):
        self.sim = sim
        self.unpaid = 0          # watch wage units short, over the run (guard-pay bar: 0)
        self.low = None          # the lowest chest seen at a tick's start or end (§4.5's chest low)
        self.counts = {"store_in": 0, "kin": 0, "alms": 0, "commission": 0, "watch": 0, "unattended": 0}

    def before(self, acts=()):
        s = self.sim
        self.tick, self.n0 = s.state["tick"], len(s.events)
        self.food0, self.coin0 = totals(s)
        self.chest0, self.store0 = s.state.get("chest", 0), s.state.get("store", {}).get("food", 0)
        self.price, self.sell = s._price(), s._sell_price()
        burned = {act["family"] for act in acts if act["kind"] == "fire"}
        self.burned = sum(s.state["agents"][m]["inv"]["food"] for f in sorted(burned)
                          for m in s.state["families"][f]["members"])
        self.duty = on_duty(s)  # the tick-start set (§2.9 #6), read from the state before the step
        self.cap = s._market_cap()
        self.stall0 = s.state["market_food"]
        self._low(self.chest0)

    def _low(self, chest):
        self.low = chest if self.low is None else min(self.low, chest)

    def after(self) -> list[str]:
        s, new = self.sim, self.sim.events[self.n0:]
        st = s.state["stakes"]
        civic, market = st.get("civic"), st.get("market")
        by_id = {e.id: e for e in new}
        out = []

        def ev(i):
            return by_id.get(i) or s.events[i]

        # --- the three ledgers, with the keys' terms
        produced = sum(e.data.get("food", 0) for e in new if e.kind == "produce") \
            + sum(e.data["food"] for e in new if e.kind == "used")
        eaten = sum(1 for e in new if e.kind == "eat")
        spoiled = sum(e.data["market_food_lost"] for e in new if e.kind in ("spoil", "blight"))
        coin_made = sum(e.data.get("coin", 0) for e in new if e.kind == "produce")  # the watch's too (§2.9 #1)
        sold = sum(e.data["food"] for e in new if e.kind == "sell")
        stall_paid = sum(e.data["coin"] for e in new if e.kind == "sell_good") \
            + sum(e.data["coin"] for e in new if e.kind == "receipt" and e.data["action"] in STALL_SELLS and e.data["ok"])
        stall_took = sum(e.data["coin"] for e in new
                         if e.kind == "receipt" and e.data["action"] in STALL_BUYS and e.data["ok"])
        bought = sum(e.data["food"] for e in new
                     if e.kind == "receipt" and e.data["action"] == "buy_food" and e.data["ok"])
        tithed = sum(e.data["coin"] for e in new if e.kind == "tithe")
        spent = sum(e.data["coin"] for e in new if e.kind == "chest_spent")
        alms = sum(e.data["coin"] for e in new if e.kind == "alms")
        commission = sum(e.data["coin"] for e in new if e.kind == "commission")
        watch = sum(e.data["coin"] for e in new if e.kind == "produce" and e.data.get("from") == "chest")
        granary = sum(e.data["coin"] for e in new if e.kind == "store_in")
        food1, coin1 = totals(s)
        want_food = produced - eaten - self.burned - spoiled
        want_coin = coin_made + self.sell * sold - self.price * bought - tithed + alms + stall_paid - stall_took \
            + commission
        if food1 - self.food0 != want_food:
            out.append(f"food ledger: {food1 - self.food0} vs {want_food}")
        if coin1 - self.coin0 != want_coin:
            out.append(f"coin ledger: {coin1 - self.coin0} vs {want_coin}")
        chest = s.state.get("chest", 0)
        if chest - self.chest0 != tithed - spent - alms - watch - granary or chest < 0:
            out.append(f"chest ledger: {chest - self.chest0} vs {tithed - spent - alms - watch - granary} (chest {chest})")
        self._low(chest)
        if civic is not None:
            store, target = s.state["store"]["food"], s._granary_target()
            moved = sum(e.data.get("food", 0) for e in new if e.kind == "store_in") \
                - sum(e.data.get("food", 0) for e in new if e.kind == "store_out")  # (Engine 158: the shelf's goods)
            if store - self.store0 != moved or not 0 <= store <= target:
                out.append(f"store ledger: {store - self.store0} vs {moved} (store {store}, target {target})")
        elif "store" in s.state:
            out.append("a granary in a world without civic")

        # --- the per-event rules (§2.3, §2.5)
        for e in new:
            d = e.data
            if e.kind == "store_in":
                self.counts["store_in"] += 1
                rot = self.stall0 - self.cap  # nothing else moves the stall at 23:50 before the buy
                day = self.tick // TICKS_PER_DAY
                if civic is None or self.tick % TICKS_PER_DAY != TICKS_PER_DAY - 1 or s._winter(day) \
                        or s._winter(day + 1):
                    out.append(f"event {e.id}: store_in off a night the stall rots, or without civic")
                elif d["coin"] != d["food"] * self.price or d["price"] != self.price or d["rot"] != rot \
                        or not 0 < d["food"] <= min(d["rot"], d["room"]) or d["chest"] < civic["float"] \
                        or e.actor is not None:
                    out.append(f"event {e.id}: store_in {d} (price {self.price}, rot {rot}, float {civic['float']})")
            elif e.kind == "store_out":
                if civic is None or d["food"] != 1:
                    out.append(f"event {e.id}: store_out {d}")
                elif d["why"] == "kin":
                    self.counts["kin"] += 1
                    nxt = [x for x in new if x.kind == "eat" and x.parents == [e.id]]
                    if s.state["agents"][e.actor]["role"] not in ("child", "elder") or e.parents or len(nxt) != 1 \
                            or nxt[0].data != {"granary": 1} or nxt[0].actor != e.actor or not civic["granary"]["kin"]:
                        out.append(f"event {e.id}: kin draw {d} parents {e.parents}")
                elif d["why"] == "alms":
                    self.counts["alms"] += 1
                    r = ev(e.parents[0]) if len(e.parents) == 1 else None
                    got = s.state["alms"].get(str(e.actor), [None, 0])
                    if r is None or r.kind != "receipt" or r.data["action"] != "buy_food" or r.data["ok"] \
                            or r.data["why"] != "no stock" or r.actor != e.actor or not civic["granary"]["alms"] \
                            or got != [self.tick // TICKS_PER_DAY, got[1]] or got[1] > st["alms"]["per_day"]:
                        out.append(f"event {e.id}: food alms {d} cites {e.parents} (alms today {got})")
                else:
                    out.append(f"event {e.id}: store_out why {d['why']!r}")
            elif e.kind == "produce" and "coin" in d:
                role = s.state["agents"][e.actor]["role"]
                if market is not None and role == "trader":
                    out.append(f"event {e.id}: a trader's wage under market")
                if d.get("from") == "chest":
                    self.counts["watch"] += 1
                    shorts = [x for x in new if x.kind == "receipt" and x.data["action"] == "watch"
                              and x.parents == [e.id]]
                    want = 1 if d["coin"] < WORK_WAGE else 0
                    if civic is None or not civic["watch"] or role != "guard" or not 0 <= d["coin"] <= WORK_WAGE \
                            or len(shorts) != want or (want and shorts[0].data != {
                                "action": "watch", "ok": False, "why": "chest short", "short": WORK_WAGE - d["coin"]}):
                        out.append(f"event {e.id}: watch pay {d} ({role}), short receipts {len(shorts)}")
                    self.unpaid += WORK_WAGE - d["coin"]
                elif civic is not None and civic["watch"] and role == "guard":
                    out.append(f"event {e.id}: a guard's wage minted under civic")
            elif e.kind == "alms" and civic is not None and d["chest"] < civic["float"]:
                out.append(f"event {e.id}: alms took the chest under its float ({d})")
            elif e.kind == "chest_spent" and (d.get("for") == "upkeep") != (civic is not None):
                out.append(f"event {e.id}: chest_spent {d}")
            elif e.kind == "commission":
                self.counts["commission"] += 1
                r = ev(e.parents[0]) if len(e.parents) == 1 else None
                to = d["to"]
                ids, shares = [i for i, _ in to], [n for _, n in to]
                ok = market is not None and r is not None and r.kind == "receipt" and r.data["action"] == "buy_food" \
                    and r.data["ok"] and d["meals"] == r.data["food"] > 0 and d["coin"] == market["commission"] * d["meals"] \
                    and sum(shares) == d["coin"] and max(shares) - min(shares) <= 1 and shares == sorted(shares, reverse=True) \
                    and ids == sorted(ids) and ids == [i for i in self.duty if i != r.actor] and e.actor is None \
                    and e.origin == "rule"
                if not ok:
                    out.append(f"event {e.id}: commission {d} on {e.parents} (duty {self.duty})")
            elif e.kind == "receipt" and d["action"] == "buy_food" and d["ok"] and d.get("food", 0) > 0 \
                    and market is not None and market["commission"] > 0:
                paid = [x for x in new if x.kind == "commission" and x.parents == [e.id]]
                payees = [i for i in self.duty if i != e.actor]
                if len(paid) != (1 if payees else 0):
                    out.append(f"event {e.id}: buy of {d['food']} with payees {payees}, commissions {len(paid)}")
                if not payees:
                    self.counts["unattended"] += 1
        return [f"tick {self.tick}: {v}" for v in out]


def run_checked(sim, ticks: int, player=None) -> tuple["KeyLedger", list[str]]:
    """Step `sim` `ticks` ticks under the ledger; returns it and every violation."""
    led, bad = KeyLedger(sim), []
    player = player or {}
    for _ in range(ticks):
        acts = player.get(sim.state["tick"], [])
        led.before(acts)
        sim.step(acts)
        bad += led.after()
    return led, bad
