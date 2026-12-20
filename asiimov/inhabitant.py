"""What an inhabitant client is sent (plan/player-body-spec.md, "Protocol 2: the inhabitant scope").

The server filters and the client is never trusted to hide anything. Everything here is built field by field
from a whitelist, never as a copy of engine state (Sim._view carries traits), and it only reads the world:
the live runner calls it between ticks, and test_inhabitant checks the log still equals batch.
"""
import json

from .sim import ANSWER_ACTS, OCCASION_TICKS, PERSON_STEPS, SUB, TALK_WHY, TICKS_PER_DAY
from .goods import EFFORT, GOODS, SOURCE_WORDS
from .things import THINGS
from .sim_base import WORKPLACE
from . import sim_economy as _economy  # Engine 157's seam HELD_NO_AUTOSELL, read where it is used
from .worldmap import REACH, SEE, near, place_at
from .sim_living import shown as living_shown

# The per-tick view's keys, as the spec lists them. A new field needs a spec line, and bar 5 checks this.
VIEW_KEYS = ("tick", "place", "route", "pos", "activity", "asleep", "hunger", "food", "coin", "plan", "recent",
             "present", "kin", "market_food", "occasion", "offer", "cooldown_until", "food_price", "intent", "asks",
             "seen", "things", "carried", "goods", "need", "half_pace", "sick", "dosed", "prices", "sell_prices", "stall",
             "sources", "work", "work_waiting", "wear",
             "tithe", "chest", "civic", "household", "standing",  # Engine 156: view-only progression reads (never in the log)
             "food_sell")  # Engine 157 (Wave D G4): a held body's food at the market, what the rule would keep, the price
PUBLIC = frozenset({"fire"})            # events the whole village sees
NAMES = ("with", "to", "target", "household")  # data fields that name the villager an event is about
# Another villager's events it can see, and the fields of each: what it does in plain sight. Nothing that
# is that villager's mind (intent_*, plan_receipt), its body clock (day_rhythm) or its memory (sleep's counts).
SEEN = {"activity": ("activity", "place", "arrive", "from"), "arrive": ("place",), "wake": ("place",),
        "sleep": (), "talk": ("with", "place", "gossip"), "meet": ("with", "place"), "snub": ("with",),
        "eat": ("household",), "sell": ("food",), "sell_good": ("goods",), "fire": ("family",), "ask": ("action", "to", "what", "price"),
        "said": ("with", "text", "place", "move", "price"),  # say-1, talk-1
        # Engine 157 (Wave D G2): and whether the reply took the line as a promise (`held`: "unheld", or absent), which
        # the convo tags; never its `guard`, the engine's own reading
        "reply": ("with", "says", "answer", "held"),
        "deal": ("move", "from", "to", "food", "coin", "gives", "gets", "ok", "why"),  # talk-1, deal-1: what a yes moved, in plain sight
        "offered": ("with", "gives", "gets", "place", "later"),  # deal-1: a keyed offer, put to someone in plain sight
        # contract-1: a promise made, kept or broken, to those it names. Never why it was broken: that is the
        # breaker's own (its nature's roll, or its empty hands), and the one it was owed can't see it. A breach
        # names the player's half of a meeting that it leaves void (`voids`): what that body no longer owes; Engine
        # 158 (F-B): and the coin promised after broken work that it leaves void (`pay_void`, a clause of the same
        # contract), and a work clause's `missed` the slot that coin falls due at now (`pay_due`)
        "contract": ("parties", "with", "clauses"), "kept": ("contract", "clause", "to", "gives", "payments"),
        "breach": ("contract", "clause", "to", "owed", "voids", "pay_void"),
        "missed": ("contract", "clause", "to", "due", "pay_due"),
        "mended": ("contract", "clause", "to", "gives", "breach", "payments"),  # part B: the gives that paid toward it
        "halt": ("pos", "place", "depart", "arrive"),  # reach-1: a walker the player hailed or spoke to stops
        # relay-2b: what one villager says aloud to another as it passes something on, and the answer; overheard
        # within reach (the words), seen from further off (that it spoke)
        "voiced": ("to", "says", "turn")}
SEEN_NAMING = {**SEEN, "receipt": ("action", "ok", "why", "to", "answered", "coin", "toward", "pays"),  # also a receipt for
               # an act aimed at it (67's AI playtest, C3: how much coin a gift or a trade handed it, which it holds now;
               # part B: the promise a give paid toward, and how much of it counted)
               # relay-3 (R5): the one who asked for someone is told when they come (the `meet` before it is what
               # everyone in sight sees). Never the yes itself (`come`), nor its lapse: those are the comer's own
               "came": ("to", "via")}  # relay-3b (D): and through whom they asked
# Another's act aimed at it that failed before reaching it: it saw nothing (and "no coin" would show another's
# purse). Kept when it settles a held ask (parents beyond the act: the ask), which the villager did see.
UNSEEN_WHY = ("target not here", "target asleep", "no coin")
# reach-1 (Steering 2026-11-23 20:26Z): what sight alone shows of someone who is neither at its place nor in
# reach: who stands where, and that someone spoke, without the words. No activity, sleep, meal, sale or deal.
SIGHT = {"activity": ("place", "arrive", "from"), "arrive": ("place",), "halt": ("pos", "place", "depart", "arrive"),
         "talk": ("with", "place"), "said": ("with", "place"), "reply": ("with",), "offered": ("with", "place"),
         "voiced": ("to",)}
APART = ("reply", "voiced")  # words the engine marked `apart`: said once the player's body had walked out of reach


def _pos(sim, a) -> list[int]:
    return sim.tile(a)  # the engine's own (space-1): its slot at a place, a point on a walk, or the tile the player walked it to


def present_ids(sim, aid: int) -> list[int]:
    """Who is at the villager's place now, awake or asleep (walkers are nowhere, as in the engine)."""
    agents = sim.state["agents"]
    place = agents[aid]["place"]
    return [] if place is None else [o["id"] for o in agents if o["place"] == place and o["id"] != aid]


def sight_ids(sim, aid: int) -> list[int]:
    """Everyone the villager sees now (space-1, B1.4): those at its place, and, when it or they are out in
    the open, those within SEE tiles. Two places hide each other."""
    agents = sim.state["agents"]
    return [o["id"] for o in agents if o["id"] != aid and sim.sees(agents[aid], o)]


def near_ids(sim, aid: int) -> list[int]:
    """Those whose words and doings the villager takes in (reach-1): at its place, or within reach across open
    ground. The rest of those in sight are seen standing or walking, and no more."""
    agents = sim.state["agents"]
    return [o["id"] for o in agents if o["id"] != aid and sim.reach(agents[aid], o)]


def passing(sim, aid: int) -> dict:
    """reach-1: the walkers in sight of the villager at some time in the coming tick, each with `in`, the span
    it is in sight for ([first, last], in SUBths of the tick: sim-seconds), and `track`, the tiles it is seen
    on then, [f, x, y] a tile or so apart. Where every walker will be until the next step is known, so one
    that walks by while the body stands is seen as it passes and can be drawn, and nothing of it outside
    that span is told. Sampled every 5 sim-seconds, a third of a tile of walking."""
    agents, n0 = sim.state["agents"], sim.state["tick"] * SUB
    a, out = agents[aid], {}
    for o in agents:
        if o["id"] == aid or o["route"] is None:
            continue
        fs = [f for f in range(0, SUB, 5) if near(sim.tile_n(a, n0 + f), sim.tile_n(o, n0 + f), SEE)]
        if fs:
            run = [fs[0]]  # the first unbroken stretch: it comes into sight once as it passes
            for f in fs[1:]:
                if f != run[-1] + 5:
                    break
                run.append(f)
            ks = sorted(set(run[::3]) | {run[-1]})
            track = [[f] + sim.tile_n(o, n0 + f) for f in ks]
            last = len(track) - 1  # one that stands a while is told once at each end of its stand
            out[o["id"]] = {"in": [run[0], min(run[-1] + 4, SUB - 1)],
                            "track": [p for i, p in enumerate(track) if i in (0, last)
                                      or p[1:] != track[i - 1][1:] or p[1:] != track[i + 1][1:]]}
    return out


def _carries(sim, a, o) -> dict:
    """deal-1: the things someone in reach holds in their hands, in plain sight, so an offer can name one."""
    if "things" not in sim.state or not sim.reach(a, o):
        return {}
    return {"carries": [{"id": r["id"], "kind": r["kind"]} for r in sim.carried(o["id"])]}


def _sick(sim, o) -> dict:
    """economy-1 step 2: someone visibly ill, in a world with goods (a sick villager is seen to be, as sick-1's
    claims have it). What anyone holds of the goods is never shown."""
    ill = sim.state.get("sick", {}).get("ill", {})
    return {"sick": True} if "goods" in sim.state.get("stakes", {}) and str(o["id"]) in ill else {}


def _route(r) -> dict | None:
    return None if r is None else {"from": list(r["from"]), "to": r["to"], "depart": r["depart"], "arrive": r["arrive"]}


def welcome_world(sim, aid: int) -> dict:
    """The map, its own villager and its family. No souls, traits or params, not even its own."""
    a, agents = sim.state["agents"][aid], sim.state["agents"]
    fam = sim.state["families"][a["family"]]
    out = {"map": sim.map, "ticks_per_day": TICKS_PER_DAY,
           "me": {"id": aid, "name": a["name"], "role": a["role"], "family": a["family"], "home": a["home"]},
           "people": [{"id": o["id"], "name": o["name"], "role": o["role"]} for o in agents],  # a village knows its names
           "family": [{"id": m, "name": agents[m]["name"], "role": agents[m]["role"]} for m in fam["members"] if m != aid]}
    if "goods" in sim.state.get("stakes", {}):  # economy-1: the world's goods as a table, so a client hardcodes none
        out["goods"] = [{"id": g, "label": GOODS[g]["words"]["one"][2:], "plural": GOODS[g]["words"]["bare"],
                         "price": row["price"], "maker_role": row["maker"], "use": row["use"], "user_roles": list(row["users"])}
                        for g, row in sim.state["stakes"]["goods"]["items"].items()]
        work = sim.state["stakes"]["goods"].get("work")
        if work:  # make-work-real: the kinds of source as a table (what work there takes and gives), and the new trades
            out["sources"] = [{"kind": k, "name": SOURCE_WORDS[k]["name"], "label": SOURCE_WORDS[k]["work"],
                               "doing": SOURCE_WORDS[k]["doing"], **row} for k, row in sorted(work["sources"].items())]
            out["jobs"] = [{"role": j, "place": WORKPLACE[j], **row} for j, row in sorted(work["jobs"].items())]
        wear = sim.state["stakes"]["goods"].get("wear")
        if wear:  # step 3a: the goods that wear, as a table: the bench work one lasts, what one is made of
            out["wear"] = [{"good": g, "lasts": row["lasts"], "takes": dict(sorted(row["takes"].items()))}
                           for g, row in sorted(wear.items())]
    stakes = sim.state.get("stakes", {})
    if stakes.get("year"):  # Engine 156: the year's table (B5), so a client draws its calendar from the world's own
        out["year"] = {"yields": list(stakes["year"]["yields"]), "prices": list(stakes["year"]["prices"])}
    if stakes.get("tithe"):  # Engine 156: what the chest takes at midnight (Economy._tithe), as its rule reads it
        out["tithe"] = {"rate_pct": stakes["tithe"]["rate_pct"], "free": stakes["tithe"]["free"]}
    if sim._free_hold():  # free-body (engine 97): the body is its inhabitant's until it leaves; its old plan never runs
        out["free"] = True
    if sim._stride():  # stride-1: the tiles a real second the engine follows a walk at, so a client draws no faster
        out["stride"] = sim._stride()
    return out


def open_asks(sim, aid: int) -> list[dict]:
    """The asks standing for the villager now, as the engine holds them (state["player"]["asks"]): aimed at the body
    `aid` while it is held, each until its `until` (one at `until` times out first). The view's `asks` lists these,
    and a rest waits on them (live.py's _rest_refusal) without building a view."""
    st = sim.state
    tick = st["tick"]
    return [q for q in st.get("player", {}).get("asks", []) if st["player"]["agent"] == aid and q["until"] > tick]


def view(sim, aid: int, cache: dict | None = None) -> dict:
    """The villager at the current view tick, as the spec's whitelist. `offer` is what a deliberation would
    be offered from here (Sim._view, _situation and _offer, as _player_deliberate computes it); the engine
    decides again when the act applies, after this tick's arrivals and meals, so an act can still be
    refused with "not offered"."""
    st = sim.state
    tick, agents, a = st["tick"], st["agents"], st["agents"][aid]
    fam = st["families"][a["family"]]["members"]
    here = present_ids(sim, aid)
    going, sight = passing(sim, aid), sight_ids(sim, aid)
    r = a["route"]
    out = {"tick": tick, "place": a["place"],
           "route": _route(r),
           "pos": _pos(sim, a), "activity": a["activity"], "asleep": a["asleep"], "hunger": a["needs"]["hunger"],
           "food": a["inv"]["food"], "coin": a["inv"]["coin"],
           "plan": [{"activity": b["activity"], "start_h": b["start_h"], "end_h": b["end_h"]} for b in a["plan"] or []],
           "recent": list(a["recent"]),
           "present": [{"id": o, "name": agents[o]["name"], "role": agents[o]["role"], "kin": o in fam,
                        "has_food": agents[o]["inv"]["food"] > 0, "asleep": agents[o]["asleep"],  # say-1: who can hear you
                        "spare": agents[o]["inv"]["food"] > 1,  # food beyond the one they keep: what an ask can reach
                        "pos": _pos(sim, agents[o]), **_carries(sim, a, agents[o]), **_sick(sim, agents[o])} for o in here],
           # space-1: those in sight who aren't here with it, across open ground. Each with what draws it: its
           # tile, and its route if it is walking. reach-1: one within a tile is in reach (`reach`), may be named
           # in an act, and shows whether it sleeps; the rest are seen standing or walking, and no more.
           # Engine 158 (P1): so is a walker stopped by its line inside its place, while it waits there (_waits_inside).
           # A walker carries `in`, the span of this tick (in 600ths) it is in sight for, and one that comes
           # into sight later in the tick is listed too, to be drawn as it passes.
           "seen": [{"id": o, "name": agents[o]["name"], "role": agents[o]["role"],
                     "place": agents[o]["place"], "pos": _pos(sim, agents[o]), "route": _route(agents[o]["route"]),
                     **going.get(o, {}), **_sick(sim, agents[o]),
                     **({"reach": True, "asleep": agents[o]["asleep"], **_carries(sim, a, agents[o])}
                        if sim.reach(a, agents[o]) or sim._waits_inside(a, agents[o]) else {})}
                    for o in sight if o not in here]
           + [{"id": o, "name": agents[o]["name"], "role": agents[o]["role"], "place": None,
               "pos": g["track"][0][1:], "route": None, **g}  # not in sight yet: where it will first be seen
              for o, g in going.items() if o not in sight and o not in here],
           "kin": [{"id": m, "name": agents[m]["name"], "home": agents[m]["home"]} for m in fam if m != aid],
           "occasion": None, "offer": {}, "cooldown_until": a["cooldown_until"], "food_price": sim._price(),
           "intent": None,
           # Engine 157 (Wave D G1): a say-back ask too, with the question it asks (its `ask` event stays unwitnessed:
           # the reply carries the question in its words), so the client words its chips and offer.agree settles it
           "asks": [{"from": q["asker"], "name": agents[q["asker"]]["name"], "action": q["action"], "until": q["until"],
                     "says": says(sim.events, _ev(sim.events[q["event"]]), aid),
                     **{k: q[k] for k in ("what", "price", "gives", "gets", "paid") if k in q},
                     **({"question": sim.events[q["event"]].data["question"]} if q["action"] == "sayback" else {})}
                    for q in open_asks(sim, aid)]}  # one at `until` times out first
    it = a["intent"]
    if it:  # its own mind's words: what this body meant to do (Steering, 2026-11-10; never another's)
        out["intent"] = {"goal": it["goal"], "i": it["i"],
                         "steps": [{"do": st["do"], "target": st.get("target")} for st in it["steps"]]}
    if a["place"] == "market":
        out["market_food"] = st["market_food"]
    occ = a["occasion"]
    if occ and tick - occ["tick"] < OCCASION_TICKS:
        out["occasion"] = {"why": occ["why"], "who": occ["who"],
                           "text": sim._occasion_text(a, occ).removeprefix(" Why you stop to think: ").rstrip(".")}
    if not a["asleep"]:
        occupancy = {a["place"]: [aid] + here} if a["place"] is not None else {}
        v = sim._view(a, occupancy, reach=True)  # reach-1: the people it may name are those in reach
        if out["occasion"]:
            v["occasion"] = {k: occ.get(k) for k in ("why", "who", "detail")}
        v["offer"] = sim._offer(a, v)
        sim._situation(a, v, "deliberate")  # fills v["people"]; may cut a crowd, as for a mind
        out["offer"] = {x: (v["people"] if x in PERSON_STEPS else []) for x in sim._offer(a, v)}
        if out["asks"]:  # player-ask-1: answering an ask aimed at it, named by the asker
            out["offer"].update({x: [q["from"] for q in out["asks"]] for x in ANSWER_ACTS})
        # reach-1: who it can call to as they pass this tick: a walker still on its way that hasn't been stopped
        hail = [o for o, g in going.items() if not sim._halted(agents[o])
                and any(sim.can_hail(a, agents[o], tick * SUB + k[0]) is None for k in g["track"])]
        if hail:
            out["offer"]["hail"] = hail
    if "things" in st:  # things-1 (B3.5): the things in sight, what the body carries, and what it can do with them
        mine = sim.carried(aid)
        lying = [r for r in st["things"]["list"]  # a fixture is a map feature, always drawn (Steering 22:03Z)
                 if r["at"] is not None and (THINGS[r["kind"]]["stands"] or sim.sees_thing(a, r))]
        out["things"] = [{"id": r["id"], "kind": r["kind"], "pos": list(r["at"]),
                          **({"reach": True} if sim.beside(a, r, tick * SUB) else {}),
                          **({"yours": True} if THINGS[r["kind"]]["own"] and sim.thing_owner(a, r) else {})}
                         for r in lying]
        out["carried"] = [{"id": r["id"], "kind": r["kind"]} for r in mine]
        if not a["asleep"]:
            beside = [r for r in lying if sim.beside(a, r, tick * SUB)]
            use = [r["id"] for r in beside + mine
                   if THINGS[r["kind"]]["use"] and (r["holder"] == aid or sim.thing_owner(a, r))
                   and THINGS[r["kind"]]["use"].get("verb", "") in ("", *out["offer"])]
            take = [r["id"] for r in beside if THINGS[r["kind"]]["carry"]] \
                if len(mine) < st["stakes"]["things"]["carry"] else []
            hand = [o for o in near_ids(sim, aid) if not agents[o]["asleep"]] if mine else []
            for verb, ids in (("take", take), ("use", use), ("drop", [r["id"] for r in mine]), ("hand", hand)):
                if ids:
                    out["offer"][verb] = ids
    if "goods" in st.get("stakes", {}):  # economy-1: the body's counts of the world's goods, beside food and coin
        items = st["stakes"]["goods"]["items"]
        out["goods"] = {g: a["inv"][g] for g in items}
        # step 2: the goods its trade's work needs and it has none of for today; whether work would go at half pace
        # now (an input missing, or sick); the days its sickness has left (0: well)
        ill = st.get("sick", {}).get("ill", {}).get(str(aid))
        out["need"] = [sim._good_of(n) for n in sim._trade_needs(a) if sim._lacks(a, n)]
        out["sick"] = 0 if ill is None else max(1, -(-(ill - tick) // TICKS_PER_DAY))
        out["dosed"] = ill is not None and str(aid) in st.get("sick", {}).get("dosed", {})
        out["half_pace"] = bool(out["need"]) or ill is not None
        worn = {g: 100 - a.get("wear", {}).get(g, 0) * 100 // (row["lasts"] * EFFORT)  # step 3a: the life left in the
                for g, row in sorted(sim._wear().items())                              # one in hand, in a hundred
                if (a["role"] in items[g]["users"] or g in a.get("wear", {})) and a["inv"][g] > 0}
        if worn:
            out["wear"] = worn
        if "goods_stall" in st:  # Current one-unit quotes anywhere, stock and trade offers only at the market.
            out["prices"] = {g: sim._good_price(g) for g in items}
            out["sell_prices"] = {g: sim._stall_pays(g) for g in items}
            if a["place"] == "market":
                out["stall"] = {g: st["goods_stall"][g]["stock"] for g in items}
        if not a["asleep"]:
            makers = [o for o in near_ids(sim, aid) if not agents[o]["asleep"] and sim._good_of(agents[o]["role"])]
            if makers:  # whom in reach it can buy a unit of their own good from, at the posted price
                out["offer"]["buy_good"] = makers
                if "split" in sim._goods():  # step 3b: what each of them makes; a buy may name one (`good`)
                    out["offer"]["buy_goods"] = {str(o): sim._goods_made(agents[o]["role"]) for o in makers}
            if "stall" in out:  # step 3a: at the market, the goods the stall holds any of, and those in the body's
                has = [g for g in items if out["stall"][g] > 0]  # hands that the stall has room for
                room = [g for g in items if a["inv"][g] > 0 and out["stall"][g] < sim._stall_cap(g)[0]]
                if has:
                    out["offer"]["buy_at_stall"] = has
                if room:
                    out["offer"]["sell_at_stall"] = room
            if ill is not None and str(aid) not in st["sick"].get("dosed", {}) \
                    and any(a["inv"][g] > 0 for g, row in items.items() if row["use"] == "sick"):
                out["offer"]["take_remedy"] = []
    if "sources" in st:  # make-work-real: the sources it sees (every one of the place it stands in, or within sight in
        # the open), what each holds and how many bodies work it; what its own body is working at; those it could start on
        tile, rows = sim.tile(a), st["stakes"]["goods"]["work"]["sources"]
        seen = [r for r in st["sources"]["list"]
                if (a["place"] is not None and place_at(sim.map, r["at"]) == a["place"]) or near(tile, r["at"], SEE)]
        out["sources"] = [{"id": r["id"], "kind": r["kind"], "pos": list(r["at"]), "room": rows[r["kind"]]["room"],
                           "working": len(sim.working_at(r)),
                           **({"stock": r["stock"]} if "stock" in r else {})} for r in seen]
        doing = sim._work_view(a)
        if isinstance(doing, str):
            out["work_waiting"] = doing
        elif doing is not None:
            out["work"] = doing
        if not a["asleep"]:
            can = [r["id"] for r in seen if near(tile, r["at"], REACH) and not sim._pack_full_for(a, r["kind"])
                   and sim._source_available(r, a, sim.working_at(r))]
            if can:
                out["offer"]["work_at"] = can
                # Engine 157 (P1-1): at a field plot (a source that gives no good), whom its work may be for (the
                # act's `for`): its family and those it has met face to face (Claims._met_in_person: not someone it
                # only knows of by hearsay), by id ("Work here, for NAME")
                if any("good" not in rows[st["sources"]["list"][s]["kind"]] for s in can):
                    whom = sorted(sim._met_in_person(a) - {aid})
                    if whom:
                        out["offer"]["work_for"] = whom
    if not a["asleep"]:
        # Engine 157 (P1-4): at the market, food over what the farmer's rule keeps (Economy._food_keep), which no rule
        # sells for a held body: `[N]`, that surplus, which `sell_food` with no `count` sells ("Sell N surplus food?")
        if _economy.HELD_NO_AUTOSELL and a["place"] == "market" and a["inv"]["food"] > sim._food_keep(a):
            out["offer"]["sell_food"] = [a["inv"]["food"] - sim._food_keep(a)]
        civic = st.get("stakes", {}).get("civic") or {}  # Engine 157: the key `civic`'s gift, at the plaza
        if civic.get("gift") and a["place"] == "plaza" and (a["inv"]["coin"] > 0
                                                            or "store" in st and a["inv"]["food"] > 0):
            out["offer"]["give_chest"] = []
        if sim._hearth_offer(a):  # Engine 158 (F-C): at home on a winter day from 17:00 until the night's burn, with a
            out["offer"]["light_hearth"] = []  # wood in hand and the family's hearth not lit: "Light the hearth?"
    if _economy.HELD_NO_AUTOSELL and a["place"] == "market" and sim._possessed(a):
        # Engine 157 (Wave D G4, C13): the numbers a sale needs, at the market while held: what the farmer's rule would
        # keep back (Economy._food_keep), the food over it, and what the stall pays a unit (_sell_price, the buy price
        # less one where it has a stall); a sale of `count` food brings count x price coin
        keep = sim._food_keep(a)
        out["food_sell"] = {"keep": keep, "surplus": max(0, a["inv"]["food"] - keep), "price": sim._sell_price()}
    if not a["asleep"]:  # deal-1: whom it can put an offer to: anyone awake in reach (the engine's limits say the rest)
        to = [o for o in near_ids(sim, aid) if not agents[o]["asleep"]]
        if to:
            out["offer"]["offer"] = to
        owes = [o for o in to if sim._owed(aid, o) or sim._broken_to(agents[o], aid) is not None]  # contract-1: whom
        # in reach it can hand what it owes, or make good a word it broke to
        if owes:
            out["offer"]["settle"] = owes
    out.update(progress(sim, aid, cache))
    assert set(out) <= set(VIEW_KEYS), "a view field outside the spec's list"
    return out


SIGNS_SHOWN = 8  # Engine 156: the latest signs a view lists


def progress(sim, aid: int, cache: dict | None = None) -> dict:
    """Engine 156 (plan 01 §4.7, §5, §6.3; plan 02 P0-6): the view-only progression reads, from the state and the log
    as they stand, writing nothing (the view is never hashed into the log, and replay never builds one).
    `tithe`: when the chest next takes its share of this body's coin, and how much at its coin now (0 for a child or an
    elder, whom the rule passes over). `chest` (plaza-only, when not en route): `{coin, tithe_last?}`, the village
    chest's coin and, once a midnight has passed, last midnight's tithes. `civic`: the year's calendar (1-indexed day of
    the year, the year's length, whether it is winter, the days to the next winter day, whether today is the harvest
    day: the last with a yield before winter, when _stock_for_winter lays winter in). `household`: the family's food, the
    winter's need (3 meals a day for each member over the year's winter days, _stock_for_winter's arithmetic; 0 in a
    year with no winter) and the ids of the family's sick. `standing`: the words this body kept, broke and made good,
    and its latest signs (SIGNS_SHOWN), only from events it took part in: its own `kept`, `breach` and `mended`, and
    gifts of food or coin between it and another (Economy's ok give receipts).
    Engine 157 (Wave D G6, G8): under the key `civic`, `chest` also holds the granary (`granary`: its food and the
    target it fills to, _granary_target), the float the chest keeps (`float`), and once a day has ended what the chest
    took and spent on it (`last_day`, _last_day). Nothing of the chest is ever under `civic`, the calendar, which the
    notice board reads beside it (C10). Wave D G9: `cache`, a dict the caller keeps between views (the live runner's),
    makes `standing` read only the events since the last view of the same body (_standing); the answer is the full
    scan's."""
    st, out = sim.state, {}
    tick, a = st["tick"], st["agents"][aid]
    stakes = st.get("stakes", {})
    t = stakes.get("tithe")
    if t:
        at = tick if tick and tick % TICKS_PER_DAY == 0 else (tick // TICKS_PER_DAY + 1) * TICKS_PER_DAY
        coin = 0 if a["role"] in ("child", "elder") else max(0, a["inv"]["coin"] - t["free"]) * t["rate_pct"] // 100
        out["tithe"] = {"at": at, "coin": coin}
    if "chest" in st and a["place"] == "plaza" and a.get("route") is None:
        chest = {"coin": st["chest"]}
        last_mid = ((tick - 1) // TICKS_PER_DAY) * TICKS_PER_DAY if tick > 0 else 0
        if last_mid > 0:
            tithed = 0
            for e in reversed(sim.events):
                if e.tick < last_mid:
                    break
                if e.tick == last_mid and e.kind == "tithe":
                    tithed += e.data.get("coin", 0)
            chest["tithe_last"] = tithed
        civic = stakes.get("civic")
        if civic is not None:  # Engine 157 (Wave D G6): the granary, the float and the last day's spending
            chest["granary"] = {"food": st["store"]["food"], "target": sim._granary_target()}
            chest["float"] = civic["float"]
            if tick >= TICKS_PER_DAY:
                chest["last_day"] = _last_day(sim, tick // TICKS_PER_DAY - 1, cache)
        out["chest"] = chest
    y = stakes.get("year")
    if y:
        n, day = len(y["yields"]), tick // TICKS_PER_DAY
        winter = [y["yields"][(day + k) % n] == 0 for k in range(n + 1)]
        out["civic"] = {"day_of_year": day % n + 1,
                        "year_days": n, "winter": winter[0],
                        "days_to_winter": next((k for k in range(n + 1) if winter[k]), None),
                        "harvest_day": not winter[0] and winter[1]}
        members = st["families"][a["family"]]["members"]
        ill = st.get("sick", {}).get("ill", {})
        out["household"] = {"food": sum(st["agents"][m]["inv"]["food"] for m in members),
                            "winter_need": 3 * sum(1 for v in y["yields"] if v == 0) * len(members),
                            "sick": sorted(m for m in members if str(m) in ill)}
        if "hearth" in stakes:  # Engine 158 (F-C): the family's wood, and on a winter day whether its hearth is lit
            out["household"]["wood"] = sum(st["agents"][m]["inv"]["wood"] for m in members)  # tonight (None outside)
            out["household"]["warm_tonight"] = sim._hearth_lit(a["family"]) if winter[0] else None
    kept, broken, mended, signs = _standing(sim, aid, cache)
    out["standing"] = {"kept": kept, "broken": broken, "mended": mended, "signs": signs[-SIGNS_SHOWN:]}
    return out


def _standing(sim, aid: int, cache: dict | None = None) -> tuple:
    """`progress`'s standing: (kept, broken, mended, signs) of the body `aid`, read from the log. With `cache` (Wave D
    G9, C16: a multi-day world re-read its whole log on every view), what was read is kept under the body's id,
    [the log read, how many of its events, kept, broken, mended, the latest signs], and only the events after those are
    read; a log replaced, or shorter than the count read, or no longer holding the last event read at its place, is
    read again from its start. The log is append-only, so the answer is the full scan's."""
    st, events = sim.state, sim.events
    run = None if cache is None else cache.get(aid)
    if run is None or run[0] is not events or run[1] > len(events) or (run[1] and events[run[1] - 1] is not run[6]):
        run = [events, 0, 0, 0, 0, [], None]
        if cache is not None:
            cache[aid] = run
    kept, broken, mended, signs = run[2], run[3], run[4], run[5]
    for i in range(run[1], len(events)):
        e = events[i]
        d = e.data
        if e.kind in ("kept", "breach", "mended") and e.actor == aid:
            to = d.get("to")
            if to is None and type(d.get("breach")) is int:
                to = events[d["breach"]].data.get("to")
            kept, broken, mended = kept + (e.kind == "kept"), broken + (e.kind == "breach"), mended + (e.kind == "mended")
            word = "ill" if e.kind == "breach" else "well"
        elif e.kind == "receipt" and d.get("ok") and d.get("action") in ("give_food", "give_coin") \
                and d.get("why") in ("gave", "paid") and type(d.get("to")) is int and aid in (e.actor, d["to"]):
            to, word = d["to"] if e.actor == aid else e.actor, "well"  # (a give's receipt names its `to` only then)
        else:
            continue
        if type(to) is int and 0 <= to < len(st["agents"]) and to != aid:
            signs.append({"event": e.id, "tick": e.tick, "kind": e.kind if e.kind != "receipt" else d["action"],
                          "word": word, "with": to, "family": st["agents"][to]["family"]})
            del signs[:-SIGNS_SHOWN]  # only the latest are ever shown
    run[1:] = [len(events), kept, broken, mended, signs, events[-1] if events else None]
    return kept, broken, mended, [dict(x) for x in signs]


def _last_day(sim, day: int, cache: dict | None = None) -> dict:
    """Engine 157 (Wave D G6, C11): what the village chest took and spent on day `day` (a day that has ended, its ticks
    [day x TICKS_PER_DAY, day x TICKS_PER_DAY + TICKS_PER_DAY - 1]), from the events of that day, in one bounded
    backward scan (as `tithe_last` is read): the tithes of its midnight (`tithed`), the guards' wage the chest paid
    (`watch`: `produce` from the chest), what it bought into the granary (`granary`: `store_in`'s food and coin), alms
    in coin and the granary's food alms (`alms`), its upkeep (`chest_spent` for upkeep) and gifts to the village
    (`gifts`: `chest_gift` coin and food). None of those is witnessed (the chest's own events have no actor, a watch's
    pay is the guard's own produce), so the view says it. With `cache`, a day once read is kept (a day that has ended
    never changes). Engine 158 (F-C), in a world with the hearth stake only: the healers' stipend (`stipend`: `produce`
    from the chest for "healer", which is no watch's pay) and what it bought onto the village shelf (`shelf`: a
    `store_in` of wood or remedies, keyed by its good, and the coin; no granary food)."""
    events, lo = sim.events, day * TICKS_PER_DAY
    hi = lo + TICKS_PER_DAY - 1
    key = ("last_day", day)
    if cache is not None and key in cache and cache[key][0] is events and cache[key][1] <= len(events) \
            and events[cache[key][1] - 1] is cache[key][2]:
        return json.loads(json.dumps(cache[key][3]))
    out = {"day": day, "tithed": 0, "watch": 0, "granary": {"food": 0, "coin": 0}, "alms": {"coin": 0, "food": 0},
           "upkeep": 0, "gifts": {"coin": 0, "food": 0}}
    if "hearth" in sim.state.get("stakes", {}):
        out.update(stipend=0, shelf={"wood": 0, "remedy": 0, "coin": 0})
    for e in reversed(events):
        if e.tick > hi:
            continue
        if e.tick < lo:
            break
        d = e.data
        if e.kind == "tithe" and e.tick == lo:
            out["tithed"] += d.get("coin", 0)
        elif e.kind == "produce" and d.get("from") == "chest" and d.get("for") == "healer" and "stipend" in out:
            out["stipend"] += d.get("coin", 0)
        elif e.kind == "produce" and d.get("from") == "chest":
            out["watch"] += d.get("coin", 0)
        elif e.kind == "store_in" and "food" not in d and "shelf" in out:
            for g in ("wood", "remedy", "coin"):
                out["shelf"][g] += d.get(g, 0)
        elif e.kind == "store_in":
            out["granary"]["food"] += d.get("food", 0)
            out["granary"]["coin"] += d.get("coin", 0)
        elif e.kind == "alms":
            out["alms"]["coin"] += d.get("coin", 0)
        elif e.kind == "store_out" and d.get("why") == "alms":
            out["alms"]["food"] += d.get("food", 0)
        elif e.kind == "chest_spent" and d.get("for") == "upkeep":
            out["upkeep"] += d.get("coin", 0)
        elif e.kind == "chest_gift":
            out["gifts"]["coin"] += d.get("coin", 0)
            out["gifts"]["food"] += d.get("food", 0)
    if cache is not None and events and events[-1].tick > hi:  # the day is over in the log: it never changes again
        cache[key] = (events, len(events), events[-1], json.loads(json.dumps(out)))
    return out


def cant_give(log, e: dict, aid: int) -> dict:
    """aipt3 (Steering 2026-11-20 09:07Z): why a villager answering `aid` could give nothing, as the engine told that
    villager's own prompt: `why`, a TALK_WHY key (and the `price` a "coin" names). Read from the answer's mind event,
    the reply's parent, and only what the engine withheld: a villager's own no has no reason here, its words are
    its reason, and "undecided" is no reason either. {} for any other event."""
    if e["kind"] != "reply" or e["data"].get("with") != aid or not e["parents"]:
        return {}
    d = log[e["parents"][0]].data
    deal = d.get("deal") or {}
    why = (d.get("typed") or {}).get("withheld") or deal.get("withheld")
    if why not in TALK_WHY:
        return {}
    return {"why": why, **({"price": deal["price"]} if why == "coin" and "price" in deal else {})}


def _ev(e) -> dict:
    return {"actor": e.actor, "kind": e.kind, "data": e.data, "parents": e.parents}


def witnessed(e: dict, aid: int, here: set, tick: int, near: set | None = None) -> bool:
    return _witnessed(living_shown(e), aid, here, tick, near)


def _witnessed(e: dict, aid: int, here: set, tick: int, near: set | None = None) -> bool:
    """Whether the villager would witness this event: its own, one that names it, a public one, or (on the
    tick it happens, live) one by someone in its sight (`here`: at its place, or seen across open ground, space-1).
    reach-1: of someone in sight who isn't in `near` (at its place or in reach; all of `here` when left out)
    only what SIGHT lists. Never a mind event: its own plan is in the view."""
    if e["kind"] == "ask" and e["data"].get("action") == "sayback":
        return False  # the reply carries the question. A second ask would offer a give chip.
    if e["origin"] == "mind" or e["kind"] in ("genesis", "checkpoint", "end"):
        return False
    if e["actor"] == aid or e["kind"] in PUBLIC:
        return True
    if e["kind"] in SEEN_NAMING and any(e["data"].get(k) == aid for k in NAMES):
        if e["kind"] in APART and e["data"].get("apart"):
            # hold-2 (B1.4): an answer spoken after it walked out of reach isn't heard. It is seen answering if the
            # speaker is still in sight (scrub leaves no words), and gets nothing otherwise, nor from a backlog:
            # what came of it is on its own receipt or deal
            return e["tick"] == tick and e["actor"] in here
        return not (e["kind"] == "receipt" and e["data"].get("why") in UNSEEN_WHY and len(e["parents"]) < 2)
    if e["kind"] not in SEEN or e["tick"] != tick or e["actor"] not in here:
        return False
    return near is None or e["actor"] in near or e["kind"] in SIGHT


# Acts aimed at the villager whose actor's own words it is told (Steering, 2026-11-10, joon's "show their
# reasons as words"): an ask, a gift, a sale asked for, a visit. Not a theft, an avoid or a snub: those aren't
# said to anyone's face. Refusals of the villager's own asks are the other's nature (a roll), with no words.
SAYS_ACTS = ("ask_kin", "ask_food", "buy_from", "give_food", "give_coin")
SAYS_MAX = 200     # characters of a reason shown
SAYS_DEPTH = 4     # parent links walked from the act to the actor's own mind event (act or step: 1 or 2)


def says(log, e: dict, aid: int) -> str | None:
    """What the actor of an act aimed at `aid` said of it, from its own mind reply. The reply's `reason` is
    shown only when the reply's own action and target are this act: a reason is written for the reply's
    first action, which may be aimed at someone else. An act that is a step of the reply's intent shows the
    intent's `goal` only (review on #54). Only the actor's own events are walked (parents[0]), one field of
    one reply is read, and None when there is no mind reply (a rule or rolled act)."""
    d = e["data"]
    if e["actor"] is None or e["actor"] == aid:
        return None
    aimed = (e["kind"] == "ask" and d.get("to") == aid) or (e["kind"] == "meet" and d.get("with") == aid) \
        or (e["kind"] == "receipt" and d.get("to") == aid and d.get("action") in SAYS_ACTS)
    if not aimed or (e["kind"] == "receipt" and any(log[i].kind == "ask" for i in e["parents"][1:])):
        return None  # a held ask's answer: its words were on the ask
    act = "seek" if e["kind"] == "meet" else d.get("action")
    step, i = False, (e["parents"] or [None])[0]
    for _ in range(SAYS_DEPTH):
        if i is None or not 0 <= i < len(log) or log[i].actor != e["actor"]:
            return None
        p = log[i]
        if p.origin == "mind":
            if any(0 <= j < len(log) and log[j].kind == "said" for j in p.parents):
                # say-3 (review of #78): an answer to the player's line keeps its reason and goal private, and its
                # words are already on the `reply` event, so its acts carry none of their own.
                return None
            out = _parse(p.mind or {}) or {}
            own = not step and out.get("action") == act and out.get("target") == aid
            for k in (("reason", "goal") if own else ("goal",)):
                if isinstance(out.get(k), str) and out[k].strip():
                    return " ".join(out[k].split())[:SAYS_MAX]
            return None
        step = step or p.kind.startswith("intent_")
        i = (p.parents or [None])[0]
    return None


def _parse(mind: dict) -> dict | None:
    try:
        out = json.loads(mind.get("raw_output") or "")
    except (ValueError, RecursionError):
        return None
    return out if isinstance(out, dict) else None


def scrub(e: dict, aid: int, log=None, near: set | None = None) -> dict:
    """An event as an inhabitant gets it: no mind record (prompt hash, raw output), no chance-stream draws,
    and of another villager's event only the fields SEEN lists, plus (given the log) `says`: the actor's own
    words for an act aimed at this villager. reach-1: given `near`, an event by someone outside it that doesn't
    name this villager carries only what SIGHT lists: that it moved or spoke, never the words. hold-2: nor does an
    answer the engine marked `apart` (spoken once this villager had walked out of reach). living-1: a villager's own
    line (`spoke`) reaches a client as a line said aloud (`voiced`), which it already draws; given the log, an answer
    reads as one (turn "heard") only where it answers its own listener (Engine 158, P2)."""
    e = living_shown(e, log=log)
    if e["actor"] == aid:  # its own, with its own intent's goal and steps (what it meant to do)
        data = {k: v for k, v in e["data"].items() if k not in ("stream", "index", "pick_stream", "jitter_min")}
        if e["kind"] == "missed" and "other" in data and not (isinstance(data["other"], dict)
                                                               and data["other"].get("seen") == 1):
            del data["other"]  # Engine 157 (Wave D G7): where the other side was, only where the body saw them then
    elif e["kind"] in SIGHT and ((e["kind"] in APART and e["data"].get("apart")) or (
            near is not None and e["actor"] not in near and not any(e["data"].get(k) == aid for k in NAMES))):
        data = {k: e["data"][k] for k in SIGHT[e["kind"]] if k in e["data"]}
    else:
        data = {k: e["data"][k] for k in SEEN_NAMING[e["kind"]] if k in e["data"]}
        said = says(log, e, aid) if log is not None else None
        if said:
            data["says"] = said
        if log is not None:
            data.update(cant_give(log, e, aid))
    return {"id": e["id"], "tick": e["tick"], "kind": e["kind"], "origin": e["origin"], "actor": e["actor"],
            "data": data, "parents": e["parents"]}
