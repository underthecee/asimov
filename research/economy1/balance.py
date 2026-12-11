"""The balance harness of "make work real" (plan/economy-work-real-plan.md, section 7; step 1): one world in, the
numbers of the search's eight bars out, and a reader that says pass or fail for a set of worlds at one point.

    PYTHONPATH=. python balance.py world SEED [--agents 100] [--days 60] [--warm 12] [--point JSON]
                                             [--shock tools|sick|trees|cold|nudge] [--shock-day 36] [--check | --replay] > world.json
    PYTHONPATH=. python balance.py bars world.json ...      (worlds of ONE point: sizes, seeds, shocked twins)

Stub minds, no player. A world runs the play set's promise stakes with goods, the goods stall and the purse (the
stakes of purse_after.py --purse; engine 95's `--sandbox` economy). A point is a JSON object of dotted paths into
the stakes ("goods.items.tools.price": 3, "tithe.rate_pct": 10) and of "const.NAME" for a constant of
asiimov.sim_economy (exploration only: a constant is no stake, so such a world is no engine's world). The empty
point is today's economy, the baseline row.

What a world records, measured from day `warm` on ("last half" = the second half of those days):
  hungry        share of villager-ticks with hunger at 800 of 1000 or more; meals a villager-day; food made
  bare          share of work ticks done without the trade's input held (today's half pace)
  goods         per good: made, used, sold over the last half; holders' + stall stock at its start and end; the
                share of day-ends the stall stood empty or at its cap
  coin          total at warm, at the last half's start and at the end; the richest tenth's share and the tenth
                percentile of working adults' coin at the end, beside the price of a meal
  flow          coin leaving a villager's hands by what for (the booking of coin_flows.py, per villager): food
                bought, goods bought, tithe, other; `goods_share` = goods / (goods + food)
  pay           per trade: coin earned (work's pay, food and goods sold) per hour at the workplace
  by_day        the series a shock is read from: coin, food made, meals, hungry and bare shares
A shock is laid on the state at `shock_day`'s first tick and is no event, so a shocked world doesn't replay and
runs unchecked: `tools` empties every third villager's hands of work goods and takes a third of each stall's;
`sick` doubles the sickness stake's chance from that day on.

The bars (section 7; numbers Steering may move). 1 no collapse: hungry share <= 5%, bare share <= 10%, food made
>= meals. 2 every good clears: a work good's made and used within 10% over the last half, its stall neither empty
nor full on half the days. 3 coin holds: total within 10% over the last half, the richest tenth under 40%, the
tenth percentile at two meals or more. 4 goods bind: goods_share >= 30%. 5 fair pay: the best-paid trade's coin an
hour within twice the worst's. 6 shocks heal: a shocked world is back beside its unshocked twin (food made within
5%, hungry and bare within 2 points, over 7 days) within 12 days. 7 scale: bars 1 to 5 pass at every size given.
8 a greedy player: not measurable until work is an act (step 2)."""
import json, sys, time
from collections import Counter, defaultdict
from asiimov import sim_economy
from asiimov.events import Event
from asiimov.replay import replay
from asiimov.claims import COME, HEARSAY, RELAY, VOICE
from asiimov.goods import DEFAULTS, STALL_DEFAULTS
from asiimov.invariants import Checker
from asiimov.minds import StubMind
from asiimov.params import generate_population
from asiimov.sim import DEFAULT_STAKES, HOLD, MEET, TICKS_PER_DAY, WORKPLACE, Sim

HUNGRY = 800
PLAYER_EARNED = ("receipt:sell_at_stall+goods",)  # what a held body's own sale at the goods stall is logged as
EARNED = ("produce", "sell", "sell_good")  # and a sale's receipt, on the seller's side (never a gift's)
STARVED = 990


def earned(key: str) -> bool:
    return key in EARNED or key.endswith("(seller)") and ("+goods" in key or key.startswith("receipt:buy_from"))


def stakes(point: dict) -> dict:
    st = json.loads(json.dumps(DEFAULT_STAKES))
    st.update({"hold": dict(HOLD), "meet": dict(MEET), "contracts": {"propose": 1, "vows": 1, "between": 1},
               "relay": {**json.loads(json.dumps(RELAY)), "voice": dict(VOICE), "come": dict(COME),
                         "hearsay": dict(HEARSAY)}})
    st["goods"] = {**json.loads(json.dumps(DEFAULTS)), "stall": dict(STALL_DEFAULTS), "purse": 1}
    if point.get("work"):  # make-work-real step 2: sources and timed work (the point key "work": 1)
        from asiimov.goods import stake
        st["goods"] = json.loads(json.dumps(stake(True, True, work=True, wear=bool(point.get("wear")),
                                                    split=bool(point.get("split")), side=bool(point.get("side")),
                                                    till=bool(point.get("till")))))
    for path, v in point.items():  # step 3a: tools that wear and are made of wood (the point key "wear": 1, with "work")
        if path.startswith("const.") or path in ("work", "wear", "split", "side", "till"):  # step 3b: "split": 1, the hoe and the axe; step 5a: "side": 1
            continue
        *way, last = path.split(".")
        at = st
        for k in way:
            at = at[k]
        assert last in at, f"{path}: no such stake"
        at[last] = v
    return st


def run(seed, agents=100, days=60, warm=12, point=None, shock=None, shock_day=36, check=False, player=None):
    point = point or {}
    for path, v in point.items():
        if path.startswith("const."):
            assert hasattr(sim_economy, path[6:]), path
            setattr(sim_economy, path[6:], v)
    sim = Sim(seed, agents, StubMind(), genesis={**generate_population(seed, agents), "stakes": stakes(point)})
    ag, items = sim.state["agents"], sim.state["stakes"]["goods"]["items"]
    adults = [a for a in ag if a["role"] not in ("child", "elder")]
    roles = Counter(a["role"] for a in ag)
    work_goods = [g for g, row in items.items() if row["use"] == "work"]
    held = [a["inv"]["coin"] for a in ag]
    out, got = defaultdict(Counter), defaultdict(Counter)  # by role: coin out of / into a villager's hands, by what
    got_each, work_each = defaultdict(int), Counter()  # by villager: coin earned and ticks at work (bar 8)
    stopped = Counter()  # by trade: ticks at the workplace with every good it makes at its hold and the stall full
    side = Counter()  # by trade: ticks at work at another trade's source (step 5a)
    waiting, starved = Counter(), Counter()  # by trade: ticks with no source open to it; at a bench with no input for any good
    emit, measuring = sim._emit, [False]

    def book(i, key):
        d = ag[i]["inv"]["coin"] - held[i]
        if d and measuring[0]:
            (got if d > 0 else out)[ag[i]["role"]][key] += abs(d)
            if d > 0 and (earned(key) or key in PLAYER_EARNED and i == sim.state.get("player", {}).get("agent")):
                got_each[i] += d
        held[i] = ag[i]["inv"]["coin"]

    def booked(kind, origin, actor, data=None, *a, **k):
        data_ = data or {}
        key = kind + (":" + str(data_.get("action")) + ("+goods" if "goods" in data_ else "") if kind == "receipt" else "")
        for i in {x for x in (actor, data_.get("to"), data_.get("from")) if type(x) is int}:
            if 0 <= i < len(ag):
                book(i, key if i == actor or kind != "receipt" else key + " (seller)")
        return emit(kind, origin, actor, data, *a, **k)

    sim._emit = booked
    began = time.time()
    held_body = [None]  # the body a scripted player holds, once it has one
    checker, bad = (Checker(sim) if check is True and not shock else None), []  # check="replay": no Checker, the replay alone
    by_day, n, work, bare_all, hungry_ticks, starved_ticks, ticks = [], 0, Counter(), 0, 0, 0, 0
    made, used, sold = (defaultdict(Counter) for _ in range(3))  # by half ("first", "last") and good
    empty, full, stock_at = Counter(), Counter(), {}
    empty_t, full_t, window_t = Counter(), Counter(), 0  # the same two, counted every tick of the window
    coin_at, mid = {}, warm + (days - warm) // 2
    stock = lambda g: sum(a["inv"][g] for a in ag) + sim.state["goods_stall"][g]["stock"]

    def gone(a, g):  # a shock takes a tool with its wear: the holder's next one is new (until 2026-12-10 18:15Z the
        if g in a.get("wear", {}):  # wear stayed behind, so the first tool bought after a shock broke early)
            a["wear"][g] = 0
    day = {}
    while sim.state["tick"] < days * TICKS_PER_DAY:
        t = sim.state["tick"]
        d = t // TICKS_PER_DAY
        if t % TICKS_PER_DAY == 0:
            measuring[0] = d >= warm
            day = {"day": d, "coin": sum(a["inv"]["coin"] for a in ag), "food_made": 0, "meals": 0, "hungry": 0,
                   "bare": 0, "work": 0}
            by_day.append(day)
            if d in (warm, mid):
                coin_at[d] = day["coin"]
                stock_at[d] = {g: stock(g) for g in items}
            if shock and d == shock_day:
                if shock == "tools":
                    for a in ag[::3]:
                        for g in work_goods:
                            a["inv"][g] = 0
                            gone(a, g)
                    for g in work_goods:
                        sim.state["goods_stall"][g]["stock"] -= sim.state["goods_stall"][g]["stock"] // 3
                elif shock == "cold":  # a cold start: every work good gone from every hand and stall (Steering
                    for a in ag:       # 2026-12-10 14:21Z: the wood, tools, wood loop must not lock)
                        for g in work_goods:
                            a["inv"][g] = 0
                            gone(a, g)
                    for g in work_goods:
                        sim.state["goods_stall"][g]["stock"] = 0
                elif shock == "nudge":  # a control: one coin gone from one hand, to see how far a twin drifts alone
                    a = next(a for a in ag if a["inv"]["coin"] > 0)
                    a["inv"]["coin"] -= 1
                elif shock == "trees":  # bar 6 from step 2: half of every stocked source's stock gone
                    for src in sim.state.get("sources", {}).get("list", []):
                        if "stock" in src:
                            src["stock"] -= src["stock"] // 2
                elif shock == "sick":
                    sim.state["stakes"]["sick"]["chance_pm"] *= 2
                else:
                    raise SystemExit(f"no such shock: {shock}")
        acts = player(sim, t) if player else []  # bar 8: a scripted player's acts of this tick (greedy.py)
        if checker:
            bad += checker.step(acts)
        else:
            sim.step(acts)
        held_body[0] = sim.state.get("player", {}).get("agent", held_body[0])
        for i in range(len(ag)):  # what no event's parties showed (a purse's giver is in `from`; this is the rest)
            book(i, "other")
        at = [a for a in adults if a["activity"] == "work" and a["place"] == WORKPLACE[a["role"]]]
        idle = sum(1 for a in at if not sim._supplied(a))
        hung = sum(1 for a in ag if a["needs"]["hunger"] >= HUNGRY)
        day["work"] += len(at)
        day["bare"] += idle
        day["hungry"] += hung
        if d >= warm:
            work.update(a["role"] for a in at)
            work_each.update(a["id"] for a in at)
            away = [a for a in adults if a.get("side") and a["activity"] == "work" and a["place"] is not None
                    and a["place"] != WORKPLACE[a["role"]]]
            side.update(a["role"] for a in away)
            work_each.update(a["id"] for a in away)
            for a in at:
                its = sim._goods_made(a["role"])
                free = [g for g in its if a["inv"][g] < items[g]["hold"] or sim._stall_takes(g)]  # step 5b: or a dry till
                kind = sim._source_kind(a["role"]) if "sources" in sim.state else None
                if its and not free:
                    stopped[a["role"]] += 1
                elif kind is not None and not any(i == a["id"] and at_t == t for r in sim.state["sources"]["list"]
                                                  if r["kind"] == kind for i, at_t in r.get("by", [])):
                    waiting[a["role"]] += 1  # step 5a's sizing (Steering 22:29Z): at work with no source open to it
                elif free and all(any(a["inv"][m] < k for m, k in sim._wear().get(g, {}).get("takes", {}).items()) for g in free):
                    starved[a["role"]] += 1  # a bench with nothing to make any of its goods of
            bare_all += idle
            hungry_ticks += hung
            starved_ticks += sum(1 for a in ag if a["needs"]["hunger"] >= STARVED)
            ticks += len(ag)
        half = "last" if d >= mid else "first"
        for e in sim.events[n:]:
            x = e.data
            if e.kind == "produce":
                day["food_made"] += x.get("food", 0)
            elif e.kind == "eat":
                day["meals"] += 1
            elif d >= warm and e.kind in ("made", "spent"):
                for g, k in x["goods"].items():
                    (made if e.kind == "made" else used)[half][g] += k
            elif d >= warm and e.kind == "receipt" and x.get("ok") and "goods" in x:
                for g, k in x["goods"].items():
                    sold[half][g] += k
        n = len(sim.events)
        if d >= warm:
            window_t += 1
            for g in items:
                s = sim.state["goods_stall"][g]["stock"]
                empty_t[g] += s == 0
                full_t[g] += s >= sim._stall_cap(g)[0]
        if t % TICKS_PER_DAY == TICKS_PER_DAY - 1 and d >= warm:
            for g in items:
                s = sim.state["goods_stall"][g]["stock"]
                empty[g] += s == 0
                full[g] += s >= sim._stall_cap(g)[0]
    for x in by_day:
        x["hungry"] = round(x["hungry"] / (len(ag) * TICKS_PER_DAY), 4)
        x["bare"] = round(x["bare"] / max(1, x["work"]), 4)
    coins = sorted(a["inv"]["coin"] for a in adults)
    end = sum(a["inv"]["coin"] for a in ag)
    span = days - warm
    food_out = sum(c["receipt:buy_food"] for c in out.values())
    goods_out = sum(v for c in out.values() for k, v in c.items() if k.endswith("+goods"))
    tithe = sum(c["tithe"] for c in out.values())
    all_out = sum(sum(c.values()) for c in out.values())
    pay = {}
    for r in sorted(work):
        coin = sum(v for k, v in got[r].items() if earned(k))
        pay[r] = {"coin": coin, "hours": round((work[r] + side[r]) / 6, 1), "coin_an_hour": round(coin * 6 / (work[r] + side[r]), 2),
                  "by": {k: v for k, v in sorted(got[r].items()) if earned(k)}}
    post = [x for x in by_day if x["day"] >= warm]
    wall = time.time() - began
    same = None
    if checker or check == "replay" and not shock:  # L61: from the log as a file gives it back
        sim._emit = emit
        sim.finish()
        same = replay([Event(**json.loads(e.to_json())) for e in sim.events]).state_hash() == sim.state_hash()
    return {
        "seed": seed, "agents": agents, "days": days, "warm": warm, "point": point, "shock": shock,
        "shock_day": shock_day if shock else None, "roles": dict(roles),
        "violations": len(bad) if checker else None, "first": bad[:3], "replay_equal": same, "end_hash": sim.state_hash(),
        "cost": {"events_a_villager_day": round(len(sim.events) / (agents * days), 1), "ms_a_villager_day": round(1000 * wall / (agents * days), 2)},
        "hungry": {"share": round(hungry_ticks / ticks, 4), "starved_share": round(starved_ticks / ticks, 4), "meals_a_villager_day": round(sum(x["meals"] for x in post) / (agents * span), 2),
                   "food_made": sum(x["food_made"] for x in post), "meals": sum(x["meals"] for x in post)},
        "bare": {"share": round(bare_all / max(1, sum(work.values())), 4), "ticks": bare_all, "work_ticks": sum(work.values())},
        "goods": {g: {"made": made["last"][g], "used": used["last"][g], "sold": sold["last"][g],
                      "stock_start": stock_at[mid][g], "stock_end": stock(g),
                      "stall_empty_days": round(empty[g] / span, 3), "stall_full_days": round(full[g] / span, 3),
                      "stall_empty_ticks": round(empty_t[g] / max(1, window_t), 3),
                      "stall_full_ticks": round(full_t[g] / max(1, window_t), 3)} for g in items},
        "coin": {"at_warm": coin_at[warm], "at_mid": coin_at[mid], "end": end, "drift_last_half": round(end / coin_at[mid] - 1, 4),
                 "top_tenth_share": round(sum(coins[len(coins) * 9 // 10:]) / max(1, sum(coins)), 4),
                 "p10": coins[len(coins) // 10], "meal": sim._price(),
                 "till": sim.state.get("till"), "chest": sim.state.get("chest")},
        "flow": {"food": food_out, "goods": goods_out, "tithe": tithe, "other": all_out - food_out - goods_out - tithe,
                 "goods_share": round(goods_out / max(1, goods_out + food_out), 4)},
        "pay": pay, "by_day": by_day,
        # Steering 20:28Z: a maker's share of its workplace hours spent stopped (every good it makes at its hold and
        # the stall at its cap). Those ticks are among its hours at work, so a stopped maker is one that stayed.
        "stopped": {r: {"goods": sim._goods_made(r), "share": round(stopped[r] / max(1, work[r]), 4)}
                    for r in sorted(work) if sim._goods_made(r)},
        # step 5a's sizing (Steering 22:29Z): the rest of a trade's workplace hours, split. `waiting`: its trade works
        # a source and none was open to it (no stock, or no room); `starved`: a bench with no input for any good it
        # could make; `working` is what is left after those and `stopped`.
        "hours_split": {r: {"stopped": round(stopped[r] / max(1, work[r]), 4), "waiting": round(waiting[r] / max(1, work[r]), 4),
                            "starved": round(starved[r] / max(1, work[r]), 4),
                            "working": round((work[r] - stopped[r] - waiting[r] - starved[r]) / max(1, work[r]), 4),
                            "heads": roles.get(r, 0), "side": round(side[r] / max(1, work[r] + side[r]), 4)}
                        for r in sorted(work)},
        # bar 8: each villager's own coin an hour, by trade (those with a working day's hours or more in the window)
        "pay_each": {r: sorted(round(got_each[a["id"]] * 6 / work_each[a["id"]], 2) for a in adults
                               if a["role"] == r and work_each[a["id"]] >= 48 and a["id"] != held_body[0])
                     for r in sorted(work)},
        "player": None if player is None else {
            "agent": held_body[0], "role": ag[held_body[0]]["role"] if held_body[0] is not None else None,
            "coin_earned": got_each[held_body[0]], "work_hours": round(work_each[held_body[0]] / 6, 1),
            "coin_an_hour": round(got_each[held_body[0]] * 6 / max(1, work_each[held_body[0]]), 2),
            "acts": dict(Counter(f"{e.data['action']}: {e.data.get('why')}" for e in sim.events
                                 if e.kind == "receipt" and e.actor == held_body[0] and e.parents
                                 and sim.events[e.parents[0]].origin == "player"))}}


def week(w, key, d):
    xs = [x[key] for x in w["by_day"] if d <= x["day"] < d + 7]
    return sum(xs) / len(xs) if len(xs) == 7 else None


def bars(worlds):
    """Pass or fail per bar for the worlds of one point, with the numbers that decided it."""
    plain = [w for w in worlds if not w["shock"]]
    rng = lambda xs: [min(xs), max(xs)] if xs else None

    def five(ws):
        work_goods = [g for g in ws[0]["goods"] if g != "remedy"]
        hungry, bare = [w["hungry"]["share"] for w in ws], [w["bare"]["share"] for w in ws]
        fed = [round(w["hungry"]["food_made"] / w["hungry"]["meals"], 3) for w in ws]
        gap = [round(abs(w["goods"][g]["made"] - w["goods"][g]["used"]) / max(1, w["goods"][g]["used"]), 3) for w in ws for g in work_goods]
        stuck = [max(w["goods"][g]["stall_empty_days"], w["goods"][g]["stall_full_days"]) for w in ws for g in work_goods]
        drift, top = [w["coin"]["drift_last_half"] for w in ws], [w["coin"]["top_tenth_share"] for w in ws]
        p10 = [round(w["coin"]["p10"] / w["coin"]["meal"], 2) for w in ws]
        share = [w["flow"]["goods_share"] for w in ws]
        ratio = [round(max(p["coin_an_hour"] for p in w["pay"].values()) / max(0.01, min(p["coin_an_hour"] for p in w["pay"].values())), 2) for w in ws]
        return {
            "1 no collapse": {"pass": max(hungry) <= 0.05 and max(bare) <= 0.10 and min(fed) >= 1,
                              "hungry_share": rng(hungry), "bare_share": rng(bare), "food_made_per_meal": rng(fed)},
            "2 goods clear": {"pass": max(gap) <= 0.10 and max(stuck) < 0.5, "made_vs_used_gap": rng(gap),
                              "stall_empty_or_full_days": rng(stuck)},
            "3 coin holds": {"pass": max(abs(x) for x in drift) <= 0.10 and max(top) <= 0.40 and min(p10) >= 2,
                             "drift_last_half": rng(drift), "top_tenth_share": rng(top), "p10_in_meals": rng(p10)},
            "4 goods bind": {"pass": min(share) >= 0.30, "goods_share_of_spending": rng(share)},
            "5 fair pay": {"pass": max(ratio) <= 2, "best_to_worst_trade": rng(ratio),
                           "coin_an_hour": {r: rng([w["pay"][r]["coin_an_hour"] for w in ws if r in w["pay"]]) for r in sorted({r for w in ws for r in w["pay"]})}}}

    sizes = sorted({w["agents"] for w in plain})
    out = {"worlds": len(worlds), "sizes": {str(n): {"seeds": sorted(w["seed"] for w in plain if w["agents"] == n),
                                                      **five([w for w in plain if w["agents"] == n])} for n in sizes}}
    heal = {}
    for w in (w for w in worlds if w["shock"]):
        twin = next((p for p in plain if (p["seed"], p["agents"], p["days"]) == (w["seed"], w["agents"], w["days"])), None)
        back = None
        if twin:
            for d in range(w["shock_day"], w["days"] - 6):
                f, f0 = week(w, "food_made", d), week(twin, "food_made", d)
                if (f >= 0.95 * f0 and week(w, "hungry", d) <= week(twin, "hungry", d) + 0.02
                        and week(w, "bare", d) <= week(twin, "bare", d) + 0.02):
                    back = d - w["shock_day"]
                    break
        worst = max((x["bare"] for x in w["by_day"] if x["day"] >= w["shock_day"]), default=None)
        heal.setdefault(w["shock"], []).append({"agents": w["agents"], "seed": w["seed"], "days_to_heal": back,
                                                "twin": twin is not None, "worst_bare_day": worst})
    out["6 shocks heal"] = {"pass": bool(heal) and all(x["days_to_heal"] is not None and x["days_to_heal"] <= 12 for xs in heal.values() for x in xs),
                            **heal} if heal else {"pass": None, "why": "no shocked world given"}
    passes = {n: all(v["pass"] for k, v in out["sizes"][n].items() if k != "seeds") for n in out["sizes"]}
    out["7 scale"] = {"pass": len(sizes) > 1 and all(passes.values()), "bars_1_to_5_by_size": passes}
    out["8 greedy player"] = {"pass": None, "why": "not measurable until work is an act (step 2)"}
    return out


def table(worlds):
    """One markdown row a world: the numbers the bars read, for a read.md."""
    head = ("world | hungry | bare | food made / meals | wood made/used | tools made/used | stalls stuck (wood, tools) | "
            "coin drift | top tenth | p10 in meals | goods share | pay best/worst (trades) | pay by trade | events, ms a villager-day | check")
    rows = [head, "|".join(["---"] * len(head.split("|")))]
    for w in sorted(worlds, key=lambda w: (w["agents"], bool(w["shock"]), w["shock"] or "", w["seed"])):
        g, pay = w["goods"], {r: p["coin_an_hour"] for r, p in w["pay"].items()}
        earn = {r: v for r, v in pay.items() if r != "guard"}
        tl = [x for x in ("tools", "hoe", "axe") if x in g]  # step 3b: a split world's tools are the hoe and the axe
        stuck = lambda x: max(g[x]["stall_empty_days"], g[x]["stall_full_days"])  # noqa: E731
        rows.append(" | ".join(str(x) for x in (
            f"{w['agents']} v seed {w['seed']}" + (f" shock {w['shock']}" if w["shock"] else ""),
            f"{w['hungry']['share']:.1%}", f"{w['bare']['share']:.1%}",
            f"{w['hungry']['food_made'] / w['hungry']['meals']:.2f}",
            f"{g['wood']['made']}/{g['wood']['used']}",
            " ".join(f"{g[x]['made']}/{g[x]['used']}" for x in tl),
            f"{stuck('wood'):.0%}, " + " ".join(f"{stuck(x):.0%}" for x in tl), f"{w['coin']['drift_last_half']:+.1%}",
            f"{w['coin']['top_tenth_share']:.0%}", f"{w['coin']['p10'] / w['coin']['meal']:.1f}",
            f"{w['flow']['goods_share']:.0%}", f"{max(earn.values()) / max(0.01, min(earn.values())):.2f}",
            " ".join(f"{r[:4]} {v}" for r, v in sorted(pay.items())),
            f"{w['cost']['events_a_villager_day']}, {w['cost']['ms_a_villager_day']}",
            "-" if w["violations"] is None else f"{w['violations']} violations, replay {'equal' if w['replay_equal'] else 'DIFFERS'}")))
    return "\n".join(rows)


if __name__ == "__main__":
    arg = sys.argv[1:]
    if arg[0] == "table":
        print(table([json.load(open(f)) for f in arg[1:]]))
    elif arg[0] == "bars":
        print(json.dumps(bars([json.load(open(f)) for f in arg[1:]]), indent=1))
    else:
        get = lambda f, d: type(d)(arg[arg.index(f) + 1]) if f in arg else d
        print(json.dumps(run(int(arg[1]), get("--agents", 100), get("--days", 60), get("--warm", 12),
                             json.loads(get("--point", "{}")), get("--shock", "") or None, get("--shock-day", 36),
                             True if "--check" in arg else "replay" if "--replay" in arg else False)))
