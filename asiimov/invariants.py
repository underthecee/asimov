"""World invariants and the food/coin ledger, checked tick by tick.

Shared by the property tests (tests/test_invariants.py, which assert there are none) and the long
unattended run (asiimov/soak.py, which counts them and keeps going). Each check returns a list of
violation strings instead of raising, so a long run can report every one it hits.
"""
import json
from collections import Counter

from . import agenda, calls, declare, intents, records
from .memory import contract_ancestors

from .claims import COME_ASK, CUT, RANK, WORDS, day_number, refused_x, words
from .lexicon import third_person
from .memory import named_people, prompt_hash
from .sim_base import OCCASION_TICKS, SAY_MAX, _quotable
from .contracts import COUNTS, GRUDGE, LETS_GO, RESOLVED, breach_note, plan_x
from .contracts import DEFAULTS as CONTRACT_DEFAULTS, KINDS, PLAN_DAY, PLAN_PLACES, PLAN_TIME, PLAN_WAIT, PLAN_WINDOW, SLOTS, BRING_BACK, BRING_SLOT, BRING_WORDS, bring_count, bring_named, counts_ok, due_words, plan_anchor, plan_named, plan_unheld, vow_asked, vow_hedged
from .contracts import SAYBACK_TURN, sayback_intervenes, sayback_says
from .events import ORIGINS, Event
from .goods import EFFORT, GOODS, STALL_STEPS, stall_cap, stall_pays, stall_price
from .sim_living import SAY_CHARS as LIFE_SAY_CHARS, WAITS as LIFE_WAITS, new_life
from .sim_living import CAUSES, HISTORY_CAUSES, FEEL_MAX, FEEL_TALK, MOOD_BY, TRUST_BY, TRUST_BY_WHY, mood_step, trust_step
from .sim_living import AIM_CHARS, AIM_END, AIM_ENDS, IMPULSES, KIN, MINE, NEEDS as WANT_NEEDS, TENSE, THEIRS, WANTS, kin_line
from .sim_living import COME_MINE, COME_SIDES
from .sim_living import BUY as TRADE_BUY, SELL as TRADE_SELL, handed, trade_side  # Engine 157 (aim_trade)
from .sim_living import LACK_GOOD, PROMISE, PROMISE_PRESSURE, SICK_KIN
from .sim import (
    DEFAULT_STEP_TICKS, INSTANT_STEPS, REACH_STEPS,
    ASK_WAIT_TICKS, BUY_MOVE, DAWN, IDLE_TICKS, LISTEN_TICKS, PERSON_STEPS, RULE_STEPS, SAY_ACTS, STEP_DOS, SUB, TICKS_PER_DAY, Sim,
    offer_empty, offer_side_ok,
)
from .sim_base import SAY_MAX, _quotable
from .sim_economy import FARMER_SELL_PRICE, FOOD_PRICE, MARKET_KEEP_DAYS, OPENING_FOOD, WORK_WAGE, food_price, market_cap
from .sim_deals import OFFER_ATTEMPTS
from .sim_talk import DEAL_MOVE, DEAL_QUOTE, DECIDE_ATTEMPT, LINE_ATTEMPTS, NEXT, TALK_DEFAULTS, buy_words, deal_quote_line, is_price_inquiry, is_trade_payment, quote_line
from .acts import deal_sides, from_interpret, from_move, from_offer
from .sim_voice import plea_back_says, plea_says
from .interpret import DAY, DEAL_ACTS, HOUR, INTERPRET_LINE, INTERPRET_REPLY, NO_PLACE, parse, places, reciprocal_meeting
from .sim_typed import HANDS_ATTEMPT, YESNO_ATTEMPT, sayback_prompt, typed_gift
from .sim_twoway import HOUR_TICKS, TW_GOODS, TW_RELAY_WHAT, TW_WHY, TW_WINDOWS, tw_anchor, tw_draft, tw_question, tw_sleep_clash, tw_slots, tw_untimed_meeting
from . import sim_twoway as _SW  # Engine 154's seams (SAYBACK_WAIT_TICKS, tw_mixed (interpret.ALSO), tw_attaches,
# TwoWay._tw_unheld_turn, TwoWay._tw_relays_unheld), read through the module where they are patched
from . import interpret as _I, sim_deals as _SD  # Engine 155's seams (interpret.INTERPRET_GIFT_GUARD,
# sim_deals.OFFER_GIFT_SETTLES), read through the modules where no_engine_155 patches them
from . import sim as _S  # Engine 155: SPOKEN_CALLS, read through the module where it is patched
# The checker's own spoken cap: None reads sim.SPOKEN_CALLS at call time (one patch of the engine's seam moves both);
# a number set here (tests/test_answer_stays.py) overrides it for the checker alone.
SPOKEN_CALLS = None
from .sim_talk import ID_REF, clip_reply  # Engine 155: an unheld turn's own words, cleaned as Talk._reply cleans them
from . import lexicon as _L, sim_player as _SP, sim_talk as _ST, sim_typed as _STY, sim_interpret as _SIN  # Engine 156's
# seams (sim_twoway.UNHELD_HONEST, sim_talk.GIVE_SETTLES, sim_typed.NARRATION_GUARD, sim_interpret.QUESTION_GIFTS,
# sim_player.ASKS_LAPSE and WORK_HERE), read through the modules where no_engine_156 patches them
from .things import FIXTURES, GROWN, THINGS
from .worldmap import REACH, SEE, near, on_map, own_tiles, place_at, slot, tile_at, travel_ticks

BOOL_FIELDS = ("asleep", "has_food", "kin", "talk")  # talk: an answer's own hold (say-3)


def type_violations(x, path="state") -> list[str]:
    """Floats anywhere, and bools outside the fields that are meant to hold them. A state with none (every state of
    a sound world) is found clean by one flat walk; only a state with one is walked again for its paths."""
    return [] if _types_clean(x, path) else _type_paths(x, path)


def _types_clean(x, path: str) -> bool:
    """Whether _type_paths(x, path) is empty, without building a path: a bool is at home where its own key ends
    with a BOOL_FIELDS name (at the root: where `path` does), never as a list's item."""
    todo = [(x, path.endswith(BOOL_FIELDS))]
    while todo:
        v, home = todo.pop()
        t = type(v)
        if t is int or t is str or v is None:
            continue
        if t is dict or (t is not bool and t is not float and t is not list and isinstance(v, dict)):
            for k, w in v.items():
                tw = type(w)
                if tw is int or tw is str or w is None:
                    continue
                todo.append((w, tw is bool and f"{k}".endswith(BOOL_FIELDS)))  # bool has no subclass
        elif t is list or (t is not bool and t is not float and isinstance(v, list)):
            for w in v:
                tw = type(w)
                if tw is int or tw is str or w is None:
                    continue
                todo.append((w, False))
        elif t is bool:
            if not home:
                return False
        elif t is float or isinstance(v, float):
            return False
    return True


def _type_paths(x, path="state") -> list[str]:
    """type_violations's walk with each fault's path, as it was before the flat walk."""
    if isinstance(x, bool):
        return [] if path.endswith(BOOL_FIELDS) else [f"bool at {path}"]
    if isinstance(x, float):
        return [f"float at {path}"]
    out = []
    if isinstance(x, dict):
        for k, v in x.items():
            out += _type_paths(v, f"{path}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            out += _type_paths(v, f"{path}[{i}]")
    return out


def longest_trip(m: dict) -> int:
    """No walk on map `m` takes longer than this many ticks: the anchors' bounding box, corner to corner."""
    xs, ys = zip(*(p["anchor"] for p in m["places"].values()))
    return travel_ticks((min(xs), min(ys)), (max(xs), max(ys)))


def map_violations(sim: Sim, a: dict, longest: int) -> list[str]:
    """An agent is at a place on the map or walking, never both; a walk's arrival is in the future and
    exactly its travel time after it set out; sleepers are at home. Checked between ticks."""
    places, aid, r = sim.map["places"], a["id"], a["route"]
    if "at" in a:  # walk-1: a body the player walked stands on a tile, and its place is the one that holds the tile
        ok = (r is None and on_map(sim.map, a["at"]) and a["place"] == place_at(sim.map, a["at"])
              and (not a["asleep"] or a["place"] == a["home"]))
        return [] if ok else [f"agent {aid} at tile {a['at']!r}, place {a['place']!r}, route {r} (asleep {a['asleep']})"]
    if r is None:
        ok = (a["place"] in places and (not a["asleep"] or a["place"] == a["home"])
              and place_at(sim.map, sim.tile(a)) == a["place"])  # space-1: its slot is a tile of its own place
        return [] if ok else [f"agent {aid} at {a['place']!r} (asleep {a['asleep']})"]
    ok = (a["place"] is None and not a["asleep"] and r["to"] in places
          and sim.state["tick"] <= r["arrive"] <= r["depart"] + longest
          and r["arrive"] == r["depart"] + travel_ticks(r["from"], places[r["to"]]["anchor"])
          and on_map(sim.map, sim.tile(a)))  # space-1: a walker's tile is on the map
    return [] if ok else [f"agent {aid} place {a['place']!r} route {r}"]


# Events that need two agents together, and the field naming the other one. A receipt counts when it
# succeeded, or for a steal that was caught (it was attempted face to face).
TOGETHER = {"talk": "with", "meet": "with", "snub": "with", "told": "to",  # told (relay-1): a tell delivered
            "came": "to"}  # came (relay-3): the one asked for stands with the one who asked


class Bodies:
    """reach-1: where every body stands, rebuilt from the log alone, so the presence check can hold an act
    between the player's body and someone in the open to reach (B1.3) without asking the engine. It follows
    who is possessed, each walker's route (an `activity` with its `from`, a `halt`), the tile a player
    walked its body to (`moved`), and the time inside the tick of the last player act (`f`), which is the
    time the engine judges reach at. Engine 158 (P1): and until when a `halt` stands a walker still (`halted`, the
    halt's `depart`), as long as no later walk, arrival or move replaces that halt (Movement._halted)."""

    def __init__(self, sim: Sim):
        self.map = sim.map
        self.held = sim.state.get("player", {}).get("agent")
        self.routes = {a["id"]: {k: a["route"][k] for k in ("from", "to", "depart")}
                       for a in sim.state["agents"] if a["route"]}
        self.halted = {a["id"]: a["route"]["depart"] for a in sim.state["agents"] if sim._halted(a)}
        self.at = {a["id"]: list(a["at"]) for a in sim.state["agents"] if "at" in a}
        self.tick, self.f = sim.state["tick"], sim._f if sim._window == sim.state["tick"] else 0
        # make-work-real: a villager at work on a source stands at a spot beside it (Sim._source_spot), which the
        # source's own list of those at work decides and no event records. A `made` names the source of the unit
        # just finished, not the one worked now (a villager moves on from a source that is spent or full, with no
        # event). So the log bounds where it stands and doesn't fix it: its slot, or a spot of a source of its own
        # trade's kind at its place. The sources never move (the `sources` event), and a trade is for life.
        self.working = {a["id"] for a in sim.state["agents"] if a["activity"] == "work"}
        kinds = sim.state.get("stakes", {}).get("goods", {}).get("work", {}).get("sources", {})
        self.kind = {a["id"]: next((k for k, row in sorted(kinds.items()) if row["job"] == a["role"]), None)
                     for a in sim.state["agents"]}
        self.spots: dict[tuple, list] = {}  # (place, kind of source) -> the tiles a villager at work on one may stand on
        self.src_spots: dict[int, tuple] = {}  # step 5a: source id -> (its place, the tiles beside it one may stand on)
        for r in sim.state.get("sources", {}).get("list", []):
            place = place_at(self.map, r["at"])
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                beside = [r["at"][0] + dx, r["at"][1] + dy]
                spot = beside if place_at(self.map, beside) == place else list(r["at"])
                if place is not None and spot not in self.spots.setdefault((place, r["kind"]), []):
                    self.spots[place, r["kind"]].append(spot)
                if place is not None and spot not in self.src_spots.setdefault(r["id"], (place, []))[1]:
                    self.src_spots[r["id"]][1].append(spot)
        # step 5a (Steering 2026-12-10 20:00Z and 23:45Z): in a world with side work every body that starts on a
        # source logs it (`took_up`) and one back at its bench logs `left`, so the bound is that source's spots alone
        self.side = bool(sim._side())
        self.src = {a["id"]: a["src"] for a in sim.state["agents"] if a.get("src") is not None} if self.side else {}

    def see(self, e: Event, where: dict):
        """Take one event in, before `where` is updated for it."""
        d, a = e.data, e.actor
        if e.tick != self.tick:
            self.tick, self.f = e.tick, 0
        if e.kind == "possess":
            self.held = d["agent"]
        elif e.kind == "release":
            self.held = None
        elif e.kind == "act" and e.origin == "player":
            self.f = d.get("f", 0)
        elif e.kind == "activity":
            (self.working.add if d["activity"] == "work" else self.working.discard)(a)
            r = self.routes.get(a)
            if d["place"] != (r["to"] if r else where.get(a)):
                self.at.pop(a, None)  # it sets off from the tile the player had put it on
            if d.get("arrive", e.tick) == e.tick:
                self.routes.pop(a, None)
                self.halted.pop(a, None)
            elif "from" in d:
                self.routes[a] = {"from": d["from"], "to": d["place"], "depart": e.tick}
                self.halted.pop(a, None)  # a walk set off again (Movement._walk_on) or anew: no halt holds it
            # else the walk it is on goes on as it was (Movement._set_activity, same place), halt and all
        elif e.kind == "halt":
            self.routes[a] = {"from": d["pos"], "to": d["place"], "depart": d["depart"]}
            self.halted[a] = d["depart"]
        elif e.kind in ("arrive", "wake"):
            self.routes.pop(a, None)
            self.halted.pop(a, None)
        elif e.kind == "moved":
            self.routes.pop(a, None)
            self.halted.pop(a, None)
            self.at[a] = list(d["pos"])
        elif e.kind == "took_up":
            self.src[a] = d["source"]
        elif e.kind == "left":
            self.src.pop(a, None)

    def tile(self, aid: int, where: dict) -> list[int]:
        if aid in self.routes:
            r = self.routes[aid]
            return tile_at(r, self.map["places"][r["to"]]["anchor"], (self.tick - 1) * SUB + self.f, SUB)  # Sim.pos: t - 1
        return self.at[aid] if aid in self.at else slot(own_tiles(self.map, where[aid]), aid)

    def stands(self, aid: int, where: dict) -> list[list[int]]:
        """The tiles `aid` may stand on, for every rule that reads reach (meet, talk, a line said, a hand-over):
        its tile, and for a villager at work at a place that holds sources of its trade's kind, their spots. With side
        work (step 5a): the spots of the source it last took up, at that source's place, and no other."""
        out = [self.tile(aid, where)]
        if aid != self.held and aid in self.working and aid not in self.routes and aid not in self.at:
            if self.side:
                place, spots = self.src_spots.get(self.src.get(aid), (None, []))
                out += spots if place is not None and place == where.get(aid) else []
            else:
                out += self.spots.get((where.get(aid), self.kind.get(aid)), [])
        return out

    def within(self, a: int, b: int, where: dict, tiles: int) -> bool:
        return self.held in (a, b) and any(near(x, y, tiles) for x in self.stands(a, where) for y in self.stands(b, where))

    def inside(self, a: int, b: int, where: dict) -> bool:
        """hold-2: the player's body `a` stands at a place and walker `b` is still seen on a tile of that place
        (it has just set off from it): a line reaches it there."""
        return self.held == a and where.get(a) is not None and b in self.routes \
            and place_at(self.map, self.tile(b, where)) == where[a]

    def waits_inside(self, a: int, b: int, where: dict) -> bool:
        """Engine 158 (P1, Movement._waits_inside): walker `b` stands halted, its halt not yet over, on a tile of the
        place the player's body `a` stands in: while it waits there, the two are together."""
        return self.inside(a, b, where) and self.halted.get(b, -1) >= self.tick


def presence_violations(events: list[Event], start: int, where: dict, bodies: Bodies | None = None,
                        things: "Things | None" = None) -> list[str]:
    """From the log alone, in event order: every talk, meet, snub, gift, ask, steal and buy happens
    between agents at the same place (never two walkers), and every buy at the market. `where` maps
    agent id to place (None while walking) as of events[start]; it is updated in place.

    reach-1: with `bodies` (the positions, also from the log alone), an act between the player's body and
    someone else may also happen with one of them in the open, when their tiles are within reach at the
    act's time, or within sight for a hail; and a `halt` stops a walker on the tile its route puts it on.
    hold-2: a line also reaches a walker still seen inside the place the player's body stands in. Engine 158 (P1):
    and any act does, while that walker stands halted there (Bodies.waits_inside, behind sim_movement.HEAR_INSIDE).
    Engine 158 (F-C): a hearth the player's body lights by hand (light_hearth) is its family's, lit at its home."""
    from . import sim_movement as _SM  # Engine 158's seam HEAR_INSIDE, read where no_engine_158 patches it
    out = []
    for e in events[start:]:
        d, a = e.data, e.actor
        if bodies is not None:
            if e.kind == "halt" and (a not in bodies.routes or where.get(a) is not None
                                     or (bodies.see(e, where), bodies.tile(a, where))[1] != d["pos"]):
                out.append(f"event {e.id}: halt of {a}, who isn't walking there")
            elif e.kind != "halt":
                bodies.see(e, where)
            if things is not None:  # things-1: a thing is taken, put down and used from its own tile or the next
                out += things.see(e, bodies, where)
        if e.kind == "activity":
            where[a] = d["place"] if d.get("arrive", e.tick) == e.tick else None
        elif e.kind in ("arrive", "wake", "moved"):  # moved (walk-1): the place holding its tile, or None in the open
            where[a] = d["place"]
        other, tiles = d.get(TOGETHER.get(e.kind, "")), REACH
        if e.kind == "receipt" and (d["ok"] or d["why"] == "caught"):
            other = d.get("to", d.get("victim"))
            tiles = SEE if d["action"] == "hail" else REACH
            if d["action"] == "buy_food" and where.get(a) != "market":
                out.append(f"event {e.id}: bought away from the market")
        elif e.kind == "spent" and d.get("on") == "hearth" and "store" not in d and e.parents and events[0].kind == \
                "genesis":  # Engine 158 (F-C): a hearth lit by hand (light_hearth, citing the act) is lit at home
            fams, f = events[0].data["population"]["families"], d.get("household")
            if not (type(f) is int and 0 <= f < len(fams) and where.get(a) == fams[f]["home"]):
                out.append(f"event {e.id}: a hearth lit by {a} at {where.get(a)!r}, away from its home")
        if other is None:
            continue
        if where.get(a) is not None and where.get(other) is not None:
            ok = where[a] == where[other]
        else:
            ok = bodies is not None and (bodies.within(a, other, where, tiles) or (
                e.kind == "receipt" and d["action"] == "say" and bodies.inside(a, other, where)) or (
                _SM.HEAR_INSIDE and (bodies.waits_inside(a, other, where) or bodies.waits_inside(other, a, where))))
        if not ok:
            out.append(f"event {e.id}: {e.kind} between {a} at {where.get(a)!r} and {other} at {where.get(other)!r}")
    return out


class Things:
    """things-1 (B3.3): the ledger of things rebuilt from the log alone. A thing is made only in a `things`
    or a `grew` event, goes only in a `used` one, and changes hands or tiles only in `took`, `dropped` and
    `handed`, or (deal-1) between the two sides of an offer's `deal` that moved; so each kind's total changes
    only there, and the state's ledger must equal this one."""

    def __init__(self, sim: Sim):
        self.all = {r["id"]: dict(r) for r in sim.state.get("things", {}).get("list", [])}
        self.made = "things" in sim.state
        self.next = sim.state.get("things", {}).get("next", 0)

    def see(self, e: Event, bodies: Bodies, where: dict) -> list[str]:
        """Take one event in; what is wrong with it. `bodies` has already seen it."""
        d, out = e.data, []
        if e.kind in ("things", "grew"):
            if e.kind == "things" and (self.made or not e.parents):
                out.append(f"event {e.id}: things made twice, or with no possess to cite")
            if e.kind == "grew" and (not self.made or e.tick % TICKS_PER_DAY != DAWN):
                out.append(f"event {e.id}: grew before any thing, or away from dawn")
            self.made = True
            for t in d["things"]:
                if t["id"] != self.next or (t["kind"] not in (GROWN if e.kind == "grew" else THINGS)):
                    out.append(f"event {e.id}: made thing {t}")
                self.all[t["id"]], self.next = {"id": t["id"], "kind": t["kind"], "at": list(t["at"]), "holder": None}, t["id"] + 1
            return out
        if e.kind == "deal" and d["move"] == "offer" and d["ok"]:  # deal-1: each side's things change hands
            for side, frm, to in (("gives", d["from"], d["to"]), ("gets", d["to"], d["from"])):
                for tid in d[side].get("things", ()):
                    r = self.all.get(tid)
                    if r is None or r["holder"] != frm:
                        out.append(f"event {e.id}: deal moved thing {tid} ({r}), which {frm} doesn't carry")
                    else:
                        r["holder"] = to
            return out
        if e.kind not in ("took", "dropped", "used", "handed"):
            return out
        r, a = self.all.get(d["thing"]), e.actor
        if r is None or r["kind"] != d["kind"] or a != bodies.held:
            return [f"event {e.id}: {e.kind} of thing {d['thing']} ({r}) by {a}"]
        tile = bodies.tile(a, where)
        beside = r["at"] is not None and near(tile, r["at"], REACH)
        if e.kind == "took":
            if not (beside and THINGS[r["kind"]]["carry"] and d["from"] == r["at"]):
                out.append(f"event {e.id}: took {r} from {tile}")
            r["at"], r["holder"] = None, a
        elif e.kind == "dropped":
            if not (r["holder"] == a and d["at"] == tile):
                out.append(f"event {e.id}: dropped {r} at {d['at']} from {tile}")
            r["at"], r["holder"] = list(d["at"]), None
        elif e.kind == "handed":
            if r["holder"] != a:
                out.append(f"event {e.id}: handed {r}, which {a} doesn't carry")
            r["holder"] = d["to"]
        else:
            use = THINGS[r["kind"]]["use"] or {}
            if not ((beside or r["holder"] == a) and d.get("food") == use.get("food")):
                out.append(f"event {e.id}: used {r} from {tile}")
            del self.all[d["thing"]]
        return out


def thing_violations(sim: Sim, things: Things) -> list[str]:
    """The state's ledger of things against the log's, and each record's shape: exactly one of a tile and a
    holder, a tile on the map, a fixture where it was put and never held, nobody carrying more than the cap."""
    st, out = sim.state, []
    if "things" not in st:
        return ["things in the log and none in the state"] if things.made or things.all else []
    cfg = st.get("stakes", {}).get("things")
    if cfg is None:
        return ["things in a world whose stakes have none"]
    have = st["things"]["list"]
    if [r["id"] for r in have] != sorted(things.all) or any(r != things.all[r["id"]] for r in have) \
            or st["things"]["next"] != things.next:
        out.append("the state's things and the log's differ")
    carried = {}
    for r in have:
        ok = r["kind"] in THINGS and (r["at"] is None) != (r["holder"] is None)
        if ok and r["at"] is not None:
            ok = on_map(sim.map, r["at"])
        elif ok:
            ok = type(r["holder"]) is int and 0 <= r["holder"] < len(st["agents"]) and r["kind"] not in FIXTURES \
                and THINGS[r["kind"]]["carry"]
            carried[r["holder"]] = carried.get(r["holder"], 0) + 1
        if not ok:
            out.append(f"thing {r}")
    out += [f"agent {aid} carries {n} things" for aid, n in sorted(carried.items()) if n > cfg["carry"]]
    return out


def _declared_move(events, act, expected):
    stakes = events[0].data.get("population", {}).get("stakes", {})
    cap = min(3, stakes.get("contracts", {}).get("max_food", 3))
    return (stakes.get("talk", {}).get("declare") and expected == from_move("asks_food")
            and isinstance(act, dict) and act.get("count") in tuple(map(str, range(1, cap + 1)))
            and act == {**expected, "count": act["count"]})


def _declaration(events, effect):
    """Resolve a causal citation in both directions, including the speaker and the original occasion."""
    did = effect.data.get("declared")
    if type(did) is not int or did not in effect.parents or not 0 <= did < effect.id:
        return None
    ev = events[did]
    if (ev.kind == "declared" and len(ev.parents) == 2 and all(type(i) is int and 0 <= i < did for i in ev.parents)
            and ev.actor == effect.actor and ev.tick == effect.tick and effect.parents
            and ev.data.get("line") == effect.parents[0] and ev.data.get("by") == effect.actor
            and ev.data.get("to") == effect.data.get("with", effect.data.get("to"))):
        return ev


def _declared_gift(events, deal, dec, spare):
    """Both the current request and the decision (possibly held from a prior request) bound a gift."""
    n = deal.data.get("food")
    if type(n) is not int or not 1 <= n <= min(3, spare):
        return False
    if not dec:
        return n == 1
    ans = events[dec.parents[0]]
    terms = ans.data.get("deal", {})
    sid, mid, yes = dec.data.get("line"), terms.get("interpret"), terms.get("decided")
    if not all(type(i) is int and 0 <= i < ans.id for i in (sid, mid, yes)):
        return False
    decision = events[yes]
    return (dec.data.get("act") == "give" and dec.data.get("count") == n and ans.parents == [sid, mid]
            and deal.parents == [sid, ans.id, yes, dec.id] and terms.get("move") == "asks_food"
            and "withheld" not in terms and decision.kind == "mind_decide" and decision.actor == deal.actor
            and decision.data.get("with") == deal.data["to"] and _field(decision, "answer") == "yes"
            and _interpreted_move(events, ans, terms)
            and all(_declared_move(events, act, from_move("asks_food")) and n <= int(act["count"])
                    for act in (decision.data.get("act"), events[mid].data.get("act"))))


def _declared_contract(events, con):
    """Reconstruct a delivery from the private yes, or a visit from the answer and the world's clock."""
    pop = events[0].data["population"]
    stakes, d = pop["stakes"], con.data
    if not stakes.get("talk", {}).get("declare") or con.origin != "rule" or len(d["clauses"]) != 1 \
            or len(con.parents) < 3 or not all(type(i) is int and 0 <= i < con.id for i in con.parents):
        return False
    sid, mid, *rest = con.parents
    said, reading = events[sid], events[mid]
    who, to = con.actor, said.actor
    if (said.kind != "said" or said.data.get("with") != who or _tw_speech_hold(events, said, who) is None
            or reading.kind != "mind_interpret" or reading.actor != who or reading.parents != [sid] or not reading.mind
            or reading.mind.get("finish_reason") in ("error", "late", "length")
            or reading.data.get("line") != sid or reading.data.get("listener") != who or reading.data.get("speaker") != to
            or not said.tick == reading.tick == reading.data.get("filed")
            or reading.data.get("attempt") != INTERPRET_LINE or d.get("twoway") != mid
            or d.get("parties") != [who, to] or d.get("with") != to or d.get("said") != said.data["text"]
            or "confirmed" in d or _tw_released(events, said, con.id)
            or any(x.kind in ("ask", "unheld", "contract") and sid in x.parents for x in events[sid + 1:con.id])):
        return False
    terms = _tw_terms(events, said, reading, who, unified=True, allow_sleep=True)
    if not terms:
        return False
    agents, rd, clauses, r3 = terms  # (_tw_terms: a mixed reading, Engine 154, drafts neither half)
    dec = _declaration(events, con)
    if dec and ("refused" in dec.data or "proposed" in d):
        return False
    if rd["what"] in TW_GOODS:
        if clauses is None:
            return False
        yes = events[rest[0]]
        if (not _tw_decision(events, yes) or yes.parents != [sid, mid] or _field(yes, "answer") != "yes"
                or yes.mind["finish_reason"] in ("error", "late", "length") or d.get("unsaid") != r3.get("unsaid")):
            return False
        n = int(rd["count"])
        if dec:
            k = dec.data.get("count")
            if (rest != [yes.id, dec.id] or dec.data.get("act") != "promise" or type(k) is not int or not 1 <= k <= n
                    or events[dec.parents[0]].parents != [sid, yes.id]):
                return False
            clauses[0]["what"] = {rd["what"]: k}
        elif ("declared" in d or not d.get("proposed") or rest != [yes.id] or n < 2 or not any(
                x.kind == "mind_answer" and x.actor == who and x.parents == [sid, yes.id] and x.tick == con.tick
                and (x.mind["finish_reason"] in ("error", "late", "length") or _field(x, "count") is None)
                for x in events[yes.id + 1:con.id])):
            return False
        return d["clauses"] == clauses
    if (not dec or rest != [dec.id] or dec.data.get("act") != "come" or "unsaid" in d
            or not ((rd["act"], rd["by"], rd["what"]) == ("proposes", "listener", "visit")
                    or reciprocal_meeting(rd))
            or any(x.kind == "mind_decide" and sid in x.parents for x in events[sid + 1:con.id])):
        return False
    ans = events[dec.parents[0]]
    read = dec.data.get("read", {})
    if (ans.parents != [sid, mid] or _field(ans, "action") != "come" or _field(ans, "tell") not in (None, "nobody")
            or read != {k: _field(ans, k) for k in declare.SLOTS} or read["day"] not in DAY or read["hour"] not in HOUR
            or read["where"] not in ans.data.get("declare", {}).get("where", ())):
        return False
    slots = tw_slots(agents[who], agents[to], read, ans.data.get("filed", ans.tick), con.tick,
                     events[0].data["map"]["places"], stakes["contracts"].get("max_days", CONTRACT_DEFAULTS["max_days"]),
                     free_id=to if stakes.get("hold", {}).get("free") else None)
    c = d["clauses"][0]
    return (not isinstance(slots, str) and (c.get("place"), c.get("at"), c.get("due"), c.get("tw")) == slots
            and (c.get("by"), c.get("to"), c.get("kind"), c.get("what"), c.get("state")) == (who, to, "come", {}, "open"))


def _food_event(food, e, events):
    """Reconstruct holdings from genesis and transfers, independent of the giver's claimed spare."""
    k, a, d = e.kind, e.actor, e.data
    if k == "fire":
        for i in events[0].data["population"]["families"][d["family"]]["members"]:
            food[i] = 0
    elif k in ("produce", "used"):
        food[a] += d.get("food", 0)
    elif k == "eat" and "granary" not in d:  # Engine 157 (K1): a meal from the granary is none of a villager's
        food[d.get("household", a)] -= 1
    elif k == "sell":
        food[a] -= d["food"]
    elif k == "store_out" and d.get("why") == "alms":  # Engine 157 (K1): a meal the granary hands a buyer it failed
        food[a] += d["food"]
    elif k == "chest_gift":  # Engine 157 (give_chest): food a villager gives the granary
        food[a] -= d.get("food", 0)
    elif k == "deal" and d["ok"]:
        n = d.get("food", 0) + d.get("gives", {}).get("food", 0) - d.get("gets", {}).get("food", 0)
        food[d["from"]] -= n
        food[d["to"]] += n
    elif k in ("kept", "mended"):
        n = _moved(events, d).get("food", 0)
        food[a] -= n
        food[d["to"]] += n
    elif k == "plea" and d["yes"] and d["rule"] == "lend":
        food[a] += 1
        food[d["to"]] -= 1
    elif k == "receipt" and d["ok"]:
        action = d["action"]
        if action == "buy_food":
            food[a] += d["food"]
        elif action in ("ask_food", "ask_kin", "buy_from", "steal"):
            food[a] += 1
            food[d.get("victim", d.get("to"))] -= 1
        elif action in ("give_food", "barter") and "food" in d:
            food[a] -= d["food"]
            food[d["to"]] += d["food"]


def declared_violations(events, start=0, carry=None):
    """D1–D8. Follow the log independently, carrying possession, outstanding visits and effect citations."""
    if not events:
        return []
    state = {} if carry is None else carry
    if not state:
        talk = events[0].data.get("population", {}).get("stakes", {}).get("talk", {})
        state.update(on=talk.get("declare"), minimum=talk.get("min_food", TALK_DEFAULTS["min_food"]),
                     body=None, visits={}, pending={}, n=0)
        if state["on"]:
            state["food"] = [a["start"]["food"] for a in events[0].data["population"]["agents"]]
    if not state["on"]:
        return [f"event {e.id}: declaration without stake" for e in events[start:] if e.kind == "declared"]
    visits, pending, out = state["visits"], state["pending"], []
    for e in events[state["n"]:]:
        d = e.data
        state["n"] = e.id + 1
        if e.kind == "deal" and d["ok"] and d["move"] == "asks_food":
            spare = state["food"][e.actor] - state["minimum"] + 1
            if not _declared_gift(events, e, _declaration(events, e), spare):
                out.append(f"event {e.id}: D5 gift outside the private decision or live spare")
                if type(d.get("food")) is not int:
                    continue
        _food_event(state["food"], e, events)
        if e.kind == "possess":
            state["body"] = e.actor
        elif e.kind == "release":
            state["body"] = None
        elif e.kind in ("kept", "breach"):
            visits.pop((d["contract"], d["clause"]), None)
        elif e.kind == "mind_vow" or e.kind == "mind_interpret" and d.get("attempt") == INTERPRET_REPLY:
            out.append(f"event {e.id}: D1 legacy reading")
        elif e.kind == "declared":
            sid = d.get("line")
            if (len(e.parents) != 2 or not all(type(i) is int and 0 <= i < e.id for i in e.parents)
                    or type(sid) is not int or not 0 <= sid < e.id):
                out.append(f"event {e.id}: D7 invalid declaration parents")
                continue
            ans, rep = (events[i] for i in e.parents)
            offer = ans.data.get("declare", {})
            if (e.origin != "rule" or ans.kind != "mind_answer" or ans.origin != "mind" or not ans.mind or ans.parents[:1] != [sid]
                    or ans.mind["finish_reason"] in ("error", "late", "length") or events[sid].kind != "said"
                    or rep.kind != "reply" or rep.parents != [ans.id] or rep.data.get("with") != d.get("to")
                    or not ans.actor == rep.actor == e.actor == d.get("by") == events[sid].data.get("with")
                    or not ans.tick == rep.tick == e.tick or events[sid].actor != d.get("to")):
                out.append(f"event {e.id}: D7 invalid declaration source")
                continue
            if "refused" in d:
                if d["refused"] not in declare.REFUSALS and d["refused"] not in {"slot:" + k for k in TW_WHY}:
                    out.append(f"event {e.id}: D7 unknown refusal")
                continue
            if any(x.kind == "mind_decide" and sid in x.parents and _field(x, "answer") != "yes"
                   for x in events[sid + 1:e.id]):
                out.append(f"event {e.id}: D4 private refusal overridden")
            k = d.get("count")
            if (d["to"] != state["body"] or d["by"] == state["body"] or _tw_released(events, events[sid], e.id)
                    or not (d.get("act") == "come" and "come" in offer.get("actions", ()) and not rep.data.get("apart")
                            or d.get("act") == "settle" and "settle" in offer and _field(ans, "settle") == "yes"
                            and not rep.data.get("apart")
                            or d.get("act") in ("give", "promise") and type(k) is int and type(_field(ans, "count")) is int
                            and k == _field(ans, "count") and 1 <= k <= offer.get("count", 0))):
                out.append(f"event {e.id}: D7 declaration outside the offer")
            pending[e.id] = ("settle" if d.get("act") == "settle"
                             else "deal" if d.get("act") == "give" else "contract")
        elif e.kind in ("contract", "deal"):
            dec = _declaration(events, e)
            refs = [i for i in e.parents if type(i) is int and 0 <= i < e.id and events[i].kind == "declared"]
            if ("declared" in d or refs) and (not dec or refs != [dec.id] or (
                    pending.pop(dec.id, None) != e.kind if d.get("ok", True) else
                    not dec.data.get("refused") or d.get("why") != dec.data["refused"])):
                out.append(f"event {e.id}: D7 invalid or repeated declaration effect")
            if dec and e.kind == "deal" and d["ok"] and d.get("move") != "asks_food":
                out.append(f"event {e.id}: D5 declaration on a different move")
            if dec and e.kind == "contract" and not _declared_contract(events, e):
                out.append(f"event {e.id}: D2/D6 invalid declared contract")
            for i, c in enumerate(d.get("clauses", ())):
                pair = c["by"], c["to"]
                if c["kind"] == "come":
                    if pair[1] == state["body"] and pair[0] != state["body"]:
                        if not dec:
                            out.append(f"event {e.id}: D2/D3 visit without the listener's independent declaration")
                        if pair in visits.values():
                            out.append(f"event {e.id}: D3 visit already open")
                    if c["state"] == "open":
                        visits[e.id, i] = pair
                elif not dec and "twoway" in d and (d.get("proposed") or c["to"] == state["body"]):
                    single = (list(c["what"].values()) == [1] and len(e.parents) == 3
                              and _tw_decision(events, events[e.parents[2]], e))
                    if not (single or _declared_contract(events, e)):
                        out.append(f"event {e.id}: D6 delivery differs from its decision")
        elif e.kind == "receipt" and d["action"] == "settle" and e.parents:
            dec = _e154_event(events, e.parents[0], e.id)
            p1 = _e154_event(events, e.parents[1] if len(e.parents) >= 2 else None, e.id)
            if dec is not None and dec.kind == "declared":
                if (not d["ok"] or pending.pop(dec.id, None) != "settle" or e.actor != dec.actor
                        or d.get("to") != dec.data.get("to") or p1 is None
                        or p1.kind not in ("kept", "mended")):
                    out.append(f"event {e.id}: D7 invalid declared settle receipt")
        elif e.kind == "receipt" and d["action"] in ("give_food", "give_coin") and e.parents:
            turn = _e154_event(events, e.parents[0], e.id)
            if turn is not None and turn.kind == "mind_turn" and "count" in turn.data and _field(turn, "count") is not None:
                k = _field(turn, "count")
                if d["why"] == "started" or not d["ok"] and d["why"] in ("not in talk", "no target named", "no such person"):
                    continue
                if not (not d["ok"] and d["why"] == "count" or d["ok"] and type(k) is int
                        and 1 <= k <= turn.data["count"] and d.get(d["action"][5:]) == k):
                    out.append(f"event {e.id}: D8 give differs from its turn")
    if carry is None or events[-1].kind == "end":
        out.extend(f"event {i}: D7 declaration without effect" for i in pending)
    return out


def _interpreted_move(events, mind, deal) -> bool:
    """A direct private decision or answer cites the exact typed line and the ledger act that opened it."""
    if len(mind.parents) != 2 or not all(type(i) is int and 0 <= i < mind.id for i in mind.parents):
        return False
    line, reading = (events[i] for i in mind.parents)
    expected = from_move(deal.get("move"), deal.get("price"))
    return (line.kind == "said" and "move" not in line.data and reading.kind == "mind_interpret"
            and reading.parents == [line.id] and reading.actor == mind.actor and reading.tick == line.tick
            and expected is not None and (reading.data.get("act") == expected
                 or _declared_move(events, reading.data.get("act"), expected))
            and (mind.kind != "mind_decide" or mind.data.get("act") == reading.data.get("act"))
            and (mind.kind == "mind_decide" or deal.get("interpret") == reading.id))


def deal_violations(events: list[Event], start: int = 0, possessed=None) -> list[str]:
    """talk-1 (spec §3): a `deal` that moved goods cites the listener's own `mind_answer`, whose request offered
    yes and whose recorded reply says yes, and the player's `said` line that carried the move; it moves exactly
    1 food, from a villager who is never the possessed body. (With yes the only answer offered, consent nature's
    roll or a held decision, the reply only words it.) A failed deal moves nothing, so cites only.

    text-1 (spec §4): a typed deal (`typed`) cites a line said with no move and an answer that was offered food and
    whose recorded reply holds gives: food. And wherever the answer rested on a held decision (`decided`), the deal
    cites that decision: the listener's own `mind_decide` whose recorded reply parses to yes, or its `decided` roll
    with answer yes, made about this speaker and this move. So no line moves food without a recorded yes that was
    made before, and apart from, the words.

    buy-words: a typed deal may be a sale (move wants_to_buy_food) where the answer's recorded reply opens with the
    reading's buys: yes; it moves the coin its decision's price names, and rests on the listener's own earlier
    `decided` roll about that sale. And a typed gift never stands on an answer whose line was read as a buy.
    buy x hands (Steering 2026-12-10 16:37Z): where that same line's `hands` reading already handed the seller coin as
    a gift, the sale's coin is the price less that gift (never under 0), `paid` says what was counted, and the deal
    cites the gift: no line costs more coin than the price of what it bought. And where such a line bought nothing
    (the answer was no, or the deal failed), the seller's own give_coin hands the gift back in the same commit,
    citing the answer (or the failed deal) and the gift, or says why it could not (parted, or no coin left).
    two-step buy (Steering 2026-12-11 00:18Z): the seller's yes is no sale but a quote, an `ask` of action sell_to that
    cites the answer, at its price (and paid and gift), with the engine's quote for words; a typed sale cites that
    quote and the player's own yes to it (an `agree` receipt of the buyer's, after the quote), and is checked against
    the answer the quote cites. A line whose quote stands has nothing handed back yet; one whose quote was refused,
    lapsed or failed hands its gift back where that ended. And (Steering 2026-12-11 01:56Z) no quote answers a line
    that its `hands` reading read as plain talk (telling, or other): a plain reading may veto an act, never cause one.
    And (Steering 2026-12-11 04:03Z) no quote is spoken that no sell_to ask holds. And (mind thread 2026-12-11 20:23Z)
    a quote that a said yes answered ends in its sale, while a yes the buyer filed "not together" (the two had parted,
    so nothing was said) is no yes: the quote ends "not together" with no sale, and nothing else ends one so."""
    from .sim_typed import PLAIN_ACTS
    out = []
    filed = {e.parents[0] for e in events[start:] if e.kind == "ask"
             and e.data.get("action") in ("sell_to", DEAL_QUOTE) and e.parents and type(e.parents[0]) is int}
    for e in events[start:]:  # Steering 2026-12-11 04:03Z: a quote is spoken only where it is filed
        mind = _e154_event(events, e.parents[0], e.id) if e.kind == "reply" and e.parents else None
        if mind is not None and mind.kind == "mind_answer":
            quote = ((mind.data.get("typed") or {}).get("buy") or {}).get("quote")
            if quote and e.data.get("says") == quote and mind.id not in filed:
                out.append(f"event {e.id}: a quote spoken that no sell_to ask holds")
    for e in events[start:]:  # two-step buy: a quote is the seller's yes to a line read as a buy, in its own words
        if e.kind == "ask" and e.data.get("action") == DEAL_QUOTE:
            mind = _e154_event(events, e.parents[0], e.id) if e.parents else None
            sale = ((mind.data.get("typed") or {}).get("buy") or {}) if mind is not None and mind.kind == "mind_answer" else {}
            said = _e154_event(events, mind.parents[0], mind.id) if mind is not None and mind.parents else None
            reading = _e154_event(events, mind.parents[1], mind.id) if mind is not None and len(mind.parents) == 2 else None
            quoted = (sale.get("move") == DEAL_MOVE
                      and sale.get("quote") == deal_quote_line(sale.get("gives", {}), sale.get("gets", {}))
                      and said is not None and said.kind == "said" and "move" not in said.data
                      and reading is not None and reading.kind == "mind_interpret"
                      and reading.parents == [said.id] and reading.actor == e.actor
                      and reading.id == sale.get("interpret")
                      and _e156_sides(reading.data.get("act"), said, sale.get("gives")) == (sale.get("gives"),
                                                                                           sale.get("gets"))
                      and any(x.kind == "reply" and x.parents == [mind.id] and x.actor == e.actor
                              and x.data.get("says") == sale["quote"] for x in events[mind.id + 1:e.id]))
            if mind is None or mind.kind != "mind_answer" or mind.actor != e.actor or not quoted \
                    or sale.get("answers") != ["yes"] or mind.data.get("offered") != ["yes"] \
                    or any(e.data.get(k) != sale.get(k) for k in ("gives", "gets")) or not sale.get("quote"):
                out.append(f"event {e.id}: a deal quote that isn't the listener's yes to an interpreted deal")
            continue
        if e.kind != "ask" or e.data.get("action") != "sell_to":
            continue
        mind = _e154_event(events, e.parents[0], e.id) if e.parents else None
        sale = ((mind.data.get("typed") or {}).get("buy") or {}) if mind is not None and mind.kind == "mind_answer" else {}
        if "interpret" in sale:
            quoted = (_interpreted_move(events, mind, sale) and sale.get("move") == BUY_MOVE
                      and sale.get("quote") == quote_line(sale["price"])
                      and any(x.kind == "reply" and x.parents == [mind.id] and x.actor == e.actor
                              and x.data.get("says") == sale["quote"] for x in events[mind.id + 1:e.id]))
        else:
            quoted = mind is not None and _field(mind, "buys") == "yes" and _field(mind, "says") == sale.get("quote")
        if mind is None or mind.kind != "mind_answer" or mind.actor != e.actor or not quoted \
                or sale.get("answers") != ["yes"] or mind.data.get("offered") != ["yes"] \
                or any(e.data.get(k) != sale.get(k) for k in ("price", "paid", "gift")) or not sale.get("quote"):
            out.append(f"event {e.id}: a quote that isn't the seller's yes to a line read as a buy")
        line = mind.parents[0] if mind is not None and mind.parents else None
        if type(line) is int and 0 <= line < e.id and any(
                x.kind == "mind_hands" and x.parents[:1] == [line] and x.actor == e.actor
                and (x.data.get("read") or {}).get("act") in PLAIN_ACTS
                for x in events[line:e.id]):  # Steering 2026-12-11 01:56Z
            out.append(f"event {e.id}: a quote to a line the `hands` reading read as plain talk")
    for e in events[start:]:  # a quote's end with no sale (Talk._quote_settle): never after a said yes; "not together"
        if e.kind != "receipt" or e.data.get("action") not in ("sell_to", DEAL_QUOTE):  # only after a yes filed apart (mind thread
            continue  # 2026-12-11 20:23Z: such a yes settled as a failed sale, a deal citing a yes that went nowhere)
        yes = next((events[p] for p in e.parents[1:] if type(p) is int and 0 <= p < e.id
                    and events[p].kind == "receipt" and events[p].data.get("action") == "agree"), None)
        if yes is not None and yes.data.get("ok"):
            out.append(f"event {e.id}: a quote its buyer said yes to ended with no sale")
        elif (e.data.get("why") == "not together") != (yes is not None and yes.data.get("why") == "not together"):
            out.append(f"event {e.id}: a quote ended \"not together\" that no yes apart answered, or the other way")
    for e in events[start:]:
        if e.kind != "deal":
            continue
        d = e.data
        if d["move"] == "offer":
            out += _offer_deal_violations(events, e)
            continue
        if d["move"] == DEAL_MOVE:
            out += _dialogue_deal_violations(events, e, possessed)
            continue
        if not all(type(p) is int and 0 <= p < e.id for p in e.parents):
            out.append(f"event {e.id}: deal malformed parents {e.parents}")
            continue
        typed = "typed" in d
        bought = typed and d["move"] == "wants_to_buy_food"  # buy-words: a typed line read as a buy
        said = next((events[p] for p in e.parents if events[p].kind == "said"), None)
        mind = next((events[p] for p in e.parents if events[p].kind == "mind_answer"), None)
        if bought:  # two-step buy: the sale cites the seller's quote and the buyer's yes to it, after the quote
            ask = next((events[p] for p in e.parents if events[p].kind == "ask"
                        and events[p].data.get("action") == "sell_to"), None)
            yes = next((events[p] for p in e.parents if events[p].kind == "receipt" and events[p].actor == d["to"]
                        and events[p].data.get("action") == "agree" and events[p].data.get("ok")), None)
            if ask is None or yes is None or yes.id < ask.id or ask.actor != d["from"] or ask.data.get("to") != d["to"] \
                    or mind is not None:
                out.append(f"event {e.id}: typed sale without the buyer's yes to the seller's quote")
            mind = _e154_event(events, ask.parents[0], ask.id) if ask is not None and ask.parents else None
            mind = mind if mind is not None and mind.kind == "mind_answer" else None
        if said is None or (("move" in said.data or d["move"] not in ("asks_food", "wants_to_buy_food")) if typed
                            else said.data.get("move") != d["move"]):
            out.append(f"event {e.id}: deal without a line said with its move")
        dec = _declaration(events, e)
        counted = (dec and d["move"] == "asks_food" and dec.data.get("act") == "give" and "refused" not in dec.data
                   and d.get("food") == dec.data.get("count") and type(d["food"]) is int and 1 <= d["food"] <= 3
                   and events[0].data["population"]["stakes"].get("talk", {}).get("declare"))
        if not (d.get("food") == 1 or counted) or e.actor != d["from"] or d["from"] == d["to"] or d["from"] == possessed \
                or (typed and ("coin" in d) != bought):
            out.append(f"event {e.id}: deal {d}")
        if mind is None or mind.actor != d["from"]:
            out.append(f"event {e.id}: deal without the listener's answer")
            continue
        deal = mind.data.get("deal", {})
        interpreted = "interpret" in deal
        if interpreted:
            if not typed or not _interpreted_move(events, mind, deal) or d["move"] != deal["move"] \
                    or said is None or mind.parents[0] != said.id:
                out.append(f"event {e.id}: deal without its interpreted move")
        elif typed and (_field(mind, "buys") == "yes") != bought:
            out.append(f"event {e.id}: typed {'sale on a line not read as a buy' if bought else 'gift on a line read as a buy'}")
        basis = mind.data.get("typed", {}) if typed and not bought and not interpreted else deal
        if bought:
            sale = (mind.data.get("typed") or {}).get("buy") or {}
            # buy x hands: coin the same line handed the seller as a gift (its `hands` reading's receipt) counts
            # toward the price, up to the price, and the sale moves the rest: re-derived here from the gift itself
            gift = next((g for g in events[said.id + 1:mind.id] if g.kind == "receipt" and g.actor == d["to"]
                         and g.data.get("action") == "give_coin" and g.data.get("ok") and g.data.get("to") == d["from"]
                         and g.parents and type(g.parents[0]) is int and 0 <= g.parents[0] < g.id
                         and events[g.parents[0]].kind == "mind_hands"
                         and events[g.parents[0]].parents[:1] == [said.id]), None) if said is not None else None
            paid = min(sale.get("price", 0), gift.data["coin"] - gift.data.get("pays", 0)) if gift is not None else 0
            # (player symmetry: coin of that line paid toward a debt the body owed the seller counts toward no price)
            if any(sale.get(k) != basis.get(k) for k in ("move", "price", "decided", "paid", "gift")) \
                    or sale.get("answers") != mind.data.get("offered") or d.get("coin") != sale.get("price", 0) - paid \
                    or d.get("paid", 0) != paid or sale.get("paid", 0) != paid \
                    or (paid and (sale.get("gift") != gift.id or gift.id not in e.parents)):
                out.append(f"event {e.id}: typed sale that isn't the sale its answer's request held")
        if typed and not bought and "promise" in basis:  # contract-2: a heard ask on a promised give moves no food now
            out.append(f"event {e.id}: typed deal on an answer that promised instead")
        if d["ok"] and typed and not bought and not interpreted:
            if not ("food" in basis.get("offered", []) and _field(mind, "gives") == "food"):
                out.append(f"event {e.id}: typed deal on an answer that wasn't an offered give")
        elif d["ok"]:
            offered = mind.data.get("offered", [])
            if not ("yes" in offered and (_field(mind, "answer") == "yes" or offered == ["yes"])):  # one answer offered is the answer
                out.append(f"event {e.id}: deal on an answer that wasn't an offered yes")
        if "decided" in basis or typed:
            dec = next((events[p] for p in e.parents if events[p].kind in ("mind_decide", "decided")), None)
            yes = dec is not None and (_field(dec, "answer") if dec.kind == "mind_decide" else dec.data.get("answer")) == "yes"
            if dec is None or dec.id != basis.get("decided") or dec.actor != d["from"] or dec.data.get("with") != d["to"] \
                    or dec.data.get("move") != d["move"] or dec.id >= mind.id or (d["ok"] and not yes) \
                    or (bought and dec.data.get("price") != d["coin"] + d.get("paid", 0)):
                out.append(f"event {e.id}: deal without the listener's own earlier yes to this speaker")
    for e in events[start:]:  # buy x hands (Steering 17:23Z): a line read as a buy that bought nothing hands its gift back
        sale = e.data.get("deal") or {} if e.kind == "mind_answer" else {}
        if sale.get("move") != "wants_to_buy_food" or "gift" not in sale or "typed" not in e.data:
            continue
        gift = _e154_event(events, sale["gift"], e.id)
        if gift is None:
            out.append(f"event {e.id}: a line read as a buy bought nothing and cites invalid gift {sale['gift']!r}")
            continue
        after = []
        for x in events[e.id + 1:]:  # the answer's own commit: its reply, its deal, the hand-back
            if x.tick != e.tick:
                break
            after.append(x)
        quote = next((x for x in after if x.kind == "ask" and x.parents[:1] == [e.id]), None)
        if quote is not None:  # two-step buy: it ends where the quote's answer ends it, or still stands
            end = next((x for x in events[quote.id + 1:] if quote.id in x.parents and (
                x.kind == "deal" or (x.kind == "receipt" and x.data.get("action") == "sell_to"))), None)
            if end is None:
                continue
            after = [x for x in events[end.id:] if x.tick == end.tick]
            deals, e = ([end] if end.kind == "deal" else []), end
        else:
            deals = [x for x in after if x.kind == "deal" and e.id in x.parents]
        backs = [x for x in after if x.kind == "receipt" and x.actor == e.actor and x.data.get("action") == "give_coin"
                 and gift.id in x.parents]
        if any(x.data.get("ok") for x in deals):
            if backs:
                out.append(f"event {e.id}: a sale that went through and handed its line's gift back too")
            continue
        cause = deals[0].id if deals else e.id
        if len(backs) != 1 or backs[0].parents[0] != cause or backs[0].data.get("to") != gift.actor \
                or (backs[0].data["ok"] and not 1 <= backs[0].data.get("coin", 0) <= gift.data["coin"] - gift.data.get("pays", 0)):
            out.append(f"event {e.id}: a line read as a buy bought nothing and its gift was not handed back")
    return out


def _e155_moved(events: list[Event], word: Event) -> dict | None:
    """Engine 155: what a `kept` or `mended` moved itself (_moved), or None where its fields can't be read as the engine
    writes them (fail closed, never raise)."""
    d = word.data
    gives, pays = d.get("gives"), d.get("payments", [])
    if not isinstance(gives, dict) or not all(type(v) is int for v in gives.values()) or not isinstance(pays, list) \
            or not all(type(r) is int and 0 <= r < word.id and events[r].kind == "receipt"
                       and isinstance(events[r].data.get("action"), str) and events[r].data["action"] in PAID_GOOD
                       and type(events[r].data.get("pays")) is int for r in pays):
        return None
    return _moved(events, d)


def _e155_covers(give, moved: dict | None) -> bool:
    """Engine 155 (Contracts._settle_pick's `covered`): a handover's counts hand over at least everything a word moved,
    and the word moved something."""
    return isinstance(give, dict) and bool(moved) and any(moved.values()) \
        and all(type(give.get(k, 0)) is int and give.get(k, 0) >= n for k, n in moved.items())


def _e156_chip_give(events: list[Event], by: Event) -> dict | None:
    """Engine 156 (P0-2, Talk._gives_settle): what the player's own Give-food or Give-coin chip `by` hands: 1 food, or a
    meal's price in coin (Economy._gift_coin: the stall's price in force with a year, else GIFT_COIN, FOOD_PRICE, which
    is that price with no year). None for any other event, or with the seam off (sim_talk.GIVE_SETTLES,
    sim_deals.OFFER_GIFT_SETTLES)."""
    if not (_ST.GIVE_SETTLES and _SD.OFFER_GIFT_SETTLES and by.kind == "act" and by.origin == "player"
            and by.data.get("action") in ("give_food", "give_coin")):
        return None
    return {"food": 1} if by.data["action"] == "give_food" else {"coin": food_price_at(events, by.id)}


def _e156_started(src: Event, r: Event) -> bool:
    """Engine 156 (P0-2): a chip's own step receipt ("started": it set off to hand it over, Sim._do_person), which is no
    part of the handover it then makes."""
    return _ST.GIVE_SETTLES and _SD.OFFER_GIFT_SETTLES and src.kind == "act" and src.origin == "player" \
        and src.data.get("action") in ("give_food", "give_coin") \
        and r.data == {"action": src.data["action"], "ok": True, "why": "started"}


def _e155_handover(events: list[Event], by: Event, word: Event) -> bool:
    """Engine 155 (Deals._offer_gift): a `kept` or `mended` its debtor's handover settled: the player's own `offer` act
    to the one it was owed, wanting nothing, promising nothing and handing no thing, whose counts cover what the word
    moved. Quiet (False) with sim_deals.OFFER_GIFT_SETTLES off. Engine 156 (P0-2): or the player's own Give-food or
    Give-coin chip to the one it was owed (_e156_chip_give), landed then or later (a step to reach them first)."""
    d = by.data
    chip = _e156_chip_give(events, by)
    if chip is not None:
        return by.actor == word.actor and d.get("target") == word.data.get("to") and by.tick <= word.tick \
            and _e155_covers(chip, _e155_moved(events, word))
    return bool(_SD.OFFER_GIFT_SETTLES and by.kind == "act" and by.origin == "player" and by.actor == word.actor
                and d.get("action") == "offer" and d.get("target") == word.data.get("to") and d.get("want") == {}
                and "later" not in d and isinstance(d.get("give"), dict) and not d["give"].get("things")
                and all(type(n) is int for n in d["give"].values()) and _e155_covers(d["give"], _e155_moved(events, word)))


def _e155_surplus(events: list[Event], e: Event) -> bool:
    """Engine 155 (Contracts._settle_act with `give`): a gift's `deal` that is the surplus of a handover that settled
    words. Its parents are exactly [its source, *the words], in order: the source a handover (_e155_handover, covering
    each word), or the unified reading of a typed gift of one good that no chip just handed (Typed._typed_give_good);
    each word the giver's `kept` or `mended` to the receiver, this tick, citing that source last, with no other deal
    citing it; and it gives exactly what the source handed less what the words moved, nothing else. Quiet (False) with
    sim_deals.OFFER_GIFT_SETTLES off."""
    d = e.data
    if not (_SD.OFFER_GIFT_SETTLES and d.get("ok") is True and len(e.parents) >= 2
            and all(type(i) is int and 0 <= i < e.id for i in e.parents)
            and e.parents[1:] == sorted(set(e.parents[1:]))):
        return False
    src, words = events[e.parents[0]], [events[i] for i in e.parents[1:]]
    chip = _e156_chip_give(events, src)  # Engine 156 (P0-2): a chip lands then, or after a step to reach them
    if (src.tick > e.tick if chip is not None else src.tick != e.tick) \
            or any(x.kind == "deal" and x.id != e.id and src.id in x.parents for x in events[src.id + 1:]):
        return False
    all_words = [x for x in events[src.id + 1:] if x.kind in ("kept", "mended") and x.parents and x.parents[-1] == src.id]
    if words != all_words:
        return False
    moved = {}
    for word in words:
        m = _e155_moved(events, word)
        if not (m and word.kind in ("kept", "mended") and word.actor == d["from"] and word.data.get("to") == d["to"]
                and word.tick == e.tick and src.id < word.id and word.parents and word.parents[-1] == src.id):
            return False
        moved = {k: moved.get(k, 0) + m.get(k, 0) for k in {*moved, *m}}
    if src.kind == "act":
        if not all(_e155_handover(events, src, word) for word in words):
            return False
        give = src.data["give"] if chip is None else chip
    else:
        read = typed_gift(src) if src.kind == "mind_interpret" else None
        goods = tuple((events[0].data["population"].get("stakes", {}).get("goods") or {}).get("items", ()))
        if _ST.GIVE_SETTLES:  # Engine 156 (P0-2): a typed give of food or coin settles first too (Typed._typed_give)
            goods = goods + ("food", "coin")
        if read is None or (read[0] in ("food", "coin") and not _ST.GIVE_SETTLES) or read[0] not in goods \
                or read[0] in src.data.get("tapped", ()) or src.data.get("speaker") != d["from"] \
                or src.data.get("listener") != d["to"] or not moved or set(moved) != {read[0]} \
                or list(d["gives"]) != [read[0]]:
            return False
        count = read[1]
        if count == "all":  # (all it held: the word and the gift between them)
            if type(d["gives"][read[0]]) is not int or d["gives"][read[0]] < 1:
                return False
            give = {read[0]: moved[read[0]] + d["gives"][read[0]]}
        elif isinstance(count, str) and count.isdigit():
            give = {read[0]: int(count)}
        else:
            return False
    return (_e155_covers(give, moved) and bool(d["gives"])
            and all(type(v) is int and v >= 1 for v in d["gives"].values())
            and d["gives"] == {k: n - moved.get(k, 0) for k, n in give.items() if n > moved.get(k, 0)})


def _e155_gift(events: list[Event], receipt: Event, word: Event | None) -> dict:
    """Engine 155: what a `settle` receipt's handover gifted past the words it settled (`word`, the last of them): the
    gives of the surplus `deal` it cites after them (one citing exactly [the receipt's source, *its words]), or {} where
    it cites none, the word is unknown or sim_deals.OFFER_GIFT_SETTLES is off."""
    if not _SD.OFFER_GIFT_SETTLES or word is None or not receipt.parents:
        return {}
    g = next((events[p] for p in receipt.parents[1:] if type(p) is int and word.id < p < receipt.id
              and events[p].kind == "deal"), None)
    words = [p for p in receipt.parents[1:] if type(p) is int and 0 <= p < receipt.id
             and events[p].kind in ("kept", "mended")]
    ok = g is not None and g.parents == [receipt.parents[0], *words] and g.data.get("move") == "offer" \
        and g.data.get("ok") is True and g.data.get("gets") == {} and isinstance(g.data.get("gives"), dict)
    return g.data["gives"] if ok else {}


def _e155_handover_violations(events: list[Event], start: int = 0) -> list[str]:
    """Engine 155: validate every handover settlement group (every `kept`/`mended`, its surplus `deal`, and its
    one `settle` receipt) end-to-end against its `offer` or typed-gift source."""
    srcs = set()
    for e in events[start:]:
        if e.kind in ("kept", "mended") and e.parents and type(e.parents[-1]) is int and 0 <= e.parents[-1] < e.id:
            s = events[e.parents[-1]]
            if (s.kind == "act" and s.data.get("action") == "offer") or s.kind in ("mind_interpret", "mind_hands") \
                    or _e156_chip_give(events, s) is not None:  # Engine 156 (P0-2): the player's Give-food/-coin chip
                srcs.add(s.id)
        elif e.kind == "receipt" and e.parents and type(e.parents[0]) is int and 0 <= e.parents[0] < e.id:
            s = events[e.parents[0]]
            if _e156_chip_give(events, s) is not None:  # a chip's receipts are its handover's only where it settled
                if e.data.get("action") == "settle":
                    srcs.add(s.id)
            elif (s.kind == "act" and s.data.get("action") == "offer") or s.kind in ("mind_interpret", "mind_hands"):
                if e.data.get("action") == "settle" or any(
                        x.kind in ("kept", "mended") and x.parents and x.parents[-1] == s.id
                        for x in events[s.id + 1:]):
                    srcs.add(s.id)
        elif e.kind == "deal" and e.data.get("move") == "offer" and e.data.get("ok") \
                and len(e.parents) >= 2 and type(e.parents[0]) is int and 0 <= e.parents[0] < e.id:
            s = events[e.parents[0]]
            if (s.kind == "act" and s.data.get("action") == "offer") or s.kind in ("mind_interpret", "mind_hands") \
                    or _e156_chip_give(events, s) is not None:
                srcs.add(s.id)
    out = []
    for sid in sorted(srcs):
        src = events[sid]
        words = [x for x in events[sid + 1:] if x.kind in ("kept", "mended") and x.parents and x.parents[-1] == sid]
        deals = [x for x in events[sid + 1:] if x.kind == "deal" and sid in x.parents]
        receipts = [x for x in events[sid + 1:] if x.kind == "receipt" and x.parents and x.parents[0] == sid
                    and not _e156_started(src, x)]
        chip = _e156_chip_give(events, src)  # Engine 156 (P0-2): a chip's handover lands when it reaches them
        when = words[0].tick if chip is not None and words and words[0].tick >= src.tick else src.tick
        group_ids = [sid, *(x.id for x in words), *(x.id for x in deals), *(x.id for x in receipts)]
        if max(group_ids) < start:
            continue
        at = max(i for i in group_ids if i >= start)
        if not words:
            out.append(f"event {at}: handover source {sid} has settle/surplus without any settled word")
            continue
        actor = src.actor if src.kind == "act" else src.data.get("with", src.data.get("speaker"))
        to = src.data.get("target") if src.kind == "act" else src.actor
        moved, bad_word = {}, False
        for w in words:
            m = _e155_moved(events, w)
            if not m or w.actor != actor or w.data.get("to") != to or w.tick != when:
                bad_word = True
                break
            moved = {k: moved.get(k, 0) + m.get(k, 0) for k in {*moved, *m}}
        if bad_word:
            out.append(f"event {at}: handover source {sid} cites mismatched settled words {[w.id for w in words]}")
            continue
        if src.kind == "act":
            if not _e155_handover(events, src, words[0]):
                out.append(f"event {at}: handover offer {sid} is not a player gift offer covering its settled words")
                continue
            give, all_mode = src.data["give"] if chip is None else chip, False
        else:
            tg = typed_gift(src)
            if tg is None or tg[0] in src.data.get("tapped", ()) or type(actor) is not int or type(to) is not int:
                out.append(f"event {at}: typed handover {sid} does not hold the gift it settled")
                continue
            what, count = tg
            all_mode = count == "all"
            give = None if all_mode else ({what: int(count)} if count.isdigit() else {})
            if not all_mode and not _SD.OFFER_GIFT_SETTLES and len(words) > 1:
                out.append(f"event {at}: typed handover {sid} settled multiple words with OFFER_GIFT_SETTLES off")
                continue
        if all_mode:
            if len(deals) > 1 or set(moved) != {what}:
                out.append(f"event {at}: count='all' handover {sid} moved invalid goods or deals")
                continue
            if deals and (deals[0].tick != src.tick or not _e155_surplus(events, deals[0])):
                out.append(f"event {deals[0].id}: surplus deal from count='all' handover {sid} is invalid")
                continue
        else:
            if not _e155_covers(give, moved):
                out.append(f"event {at}: handover {sid} gives {give}, less than settled total {moved}")
                continue
            surplus = {k: n - moved.get(k, 0) for k, n in give.items() if n > moved.get(k, 0)}
            if surplus:
                if not _SD.OFFER_GIFT_SETTLES:
                    out.append(f"event {at}: handover {sid} left surplus {surplus} with OFFER_GIFT_SETTLES off")
                    continue
                if len(deals) != 1 or deals[0].tick != when or deals[0].parents != [sid, *(w.id for w in words)] \
                        or deals[0].data.get("gives") != surplus or not _e155_surplus(events, deals[0]):
                    out.append(f"event {at}: handover {sid} surplus deal {[d.id for d in deals]} != {surplus}")
                    continue
            elif deals:
                out.append(f"event {deals[0].id}: handover {sid} emitted unexpected surplus deal {[d.id for d in deals]}")
                continue
        why = "settled" if words[0].kind == "kept" else "made good"
        want_prefix = [sid, *(w.id for w in words), *(d.id for d in deals)]
        r = receipts[0] if len(receipts) == 1 else None
        extra_ok = True if r is None else (
            all(type(p) is int and 0 <= p < r.id and events[p].kind in ("price", "good_price")
                for p in r.parents[len(want_prefix):]) if deals else len(r.parents) == len(want_prefix))
        if r is None or r.actor != actor or r.tick != when or r.data != {"action": "settle", "ok": True,
                                                                            "why": why, "to": to} \
                or r.parents[:len(want_prefix)] != want_prefix or not extra_ok:
            out.append(f"event {at}: handover {sid} missing or invalid settle receipt {[x.id for x in receipts]}")
    return out


def _e155_line(events: list[Event], mind: Event):
    """Engine 155: the words of the player's line a `mind_interpret` reads, as Interpret._interp_land hands them to
    interpret_read (`line`, for INTERPRET_GIFT_GUARD): the text of the `said` its `line` names. None (no guard, so a
    reading the guard changed fails closed) where the guard is off or the log names no such line."""
    li = mind.data.get("line")
    if not _I.INTERPRET_GIFT_GUARD or type(li) is not int or not 0 <= li < mind.id or events[li].kind != "said":
        return None
    text = events[li].data.get("text")
    return text if isinstance(text, str) else None


def _offer_deal_violations(events: list[Event], e: Event) -> list[str]:
    """deal-1 (B5.2b): an offer's `deal` is the offerer's (`from`), with two well-formed sides. A gift (nothing
    wanted) moved, and cites the player's own act that named those sides. Any other cites the `offered` event with
    its sides, the receiver's own `decided` roll about this offerer and these terms, made before the answer, and the
    receiver's `mind_answer`, whose request rested on that roll; and one that moved goods rests on a rolled yes that
    the request offered as the only answer, with nothing withheld. So no offer moves goods on a mind's word.
    acts (Phase 4 step 2): where the receiver's mind decided the terms, its own `mind_decide` (on the act's record,
    acts_violations) stands for the roll, and a yes is its recorded reply's parsed yes: the answer's words still only
    say what was decided."""
    d, out = e.data, []
    if not all(type(p) is int and 0 <= p < e.id for p in e.parents):
        return [f"event {e.id}: deal malformed parents {e.parents}"]
    cited = [events[p] for p in e.parents]
    # contract-1: an offer with a promise in it (its `offered` carries `later`) may hand over nothing now, on one
    # side or on both, and is never a gift: it is answered like any other offer
    later = any(c.kind == "offered" and "later" in c.data for c in cited)
    goods = tuple((events[0].data["population"].get("stakes", {}).get("goods") or {}).get("items", ()))  # economy-1
    sides_ok = offer_side_ok(d.get("gives"), goods) and offer_side_ok(d.get("gets"), goods) \
        and (later or not (offer_empty(d["gives"]) and offer_empty(d["gets"])))
    if not sides_ok or type(d.get("ok")) is not bool or e.actor != d["from"] or d["from"] == d["to"]:
        return [f"event {e.id}: deal {d}"]
    if offer_empty(d["gets"]) and not later:
        act = next((c for c in cited if c.kind == "act" and c.origin == "player"), None)
        reading = next((c for c in cited if c.kind == "mind_interpret"), None)
        gives_read = typed_gift(reading) if reading is not None else None
        has_words = lambda sid: any(x.kind in ("kept", "mended") and x.parents and x.parents[-1] == sid for x in events[sid + 1:])  # noqa: E731
        other_deal = lambda sid: any(x.kind == "deal" and x.id != e.id and sid in x.parents for x in events[sid + 1:])  # noqa: E731
        typed_ok = (d["ok"] is True and reading is not None and e.parents == [reading.id] and gives_read is not None
                    and gives_read[0] not in ("food", "coin") and gives_read[0] in goods
                    and gives_read[0] not in reading.data.get("tapped", ())
                    and reading.data.get("speaker") == d["from"] and reading.data.get("listener") == d["to"]
                    and list(d["gives"]) == [gives_read[0]] and type(d["gives"][gives_read[0]]) is int
                    and d["gives"][gives_read[0]] >= 1
                    and (gives_read[1] == "all" or d["gives"][gives_read[0]] == int(gives_read[1]))
                    and not has_words(reading.id) and not other_deal(reading.id))
        act_ok = (d["ok"] is True and act is not None and e.parents == [act.id] and act.actor == d["from"]
                  and act.data.get("target") == d["to"] and act.data.get("give") == d["gives"]
                  and act.data.get("want") == {} and not has_words(act.id) and not other_deal(act.id))
        if not (act_ok or typed_ok or _e155_surplus(events, e)):  # Engine 155: or a handover's surplus
            out.append(f"event {e.id}: a gift's deal without the act that gave it")
        return out
    off = next((c for c in cited if c.kind == "offered"), None)
    mind = next((c for c in cited if c.kind == "mind_answer"), None)
    dec = next((c for c in cited if c.kind in ("decided", "mind_decide")), None)
    if off is None or off.actor != d["from"] or off.data["with"] != d["to"] or off.data["gives"] != d["gives"] \
            or off.data["gets"] != d["gets"]:
        out.append(f"event {e.id}: deal without the offer it settles")
    if mind is None and d.get("why") == "gone":  # the offerer left before the answer: no call, nothing moved
        if d["ok"] or dec is None or dec.actor != d["to"] or dec.data.get("with") != d["from"] \
                or dec.data.get("move") != "offer" or dec.id >= e.id:
            out.append(f"event {e.id}: a gone offer's deal without the receiver's decision on it")
        return out
    if mind is None or mind.actor != d["to"] or mind.data.get("deal", {}).get("move") != "offer":
        return out + [f"event {e.id}: deal without the receiver's answer to an offer"]
    basis = mind.data["deal"]
    # hold-2: an answer spoken once the offerer was out of reach writes a deal that moved nothing, "gone", whether
    # the roll was a yes or a no (so the unheard answer doesn't show in whether a line follows); it still rests on
    # the receiver's own roll, made before the answer. Every other deal rests on a rolled yes.
    gone = not d["ok"] and d.get("why") == "gone"
    if dec is None or dec.actor != d["to"] or dec.data.get("with") != d["from"] or dec.data.get("move") != "offer" \
            or dec.id != basis.get("decided") or dec.id >= mind.id or (off is not None and off.id not in mind.parents) \
            or (not gone and not (_field(dec, "answer") == "yes" if dec.kind == "mind_decide"
                                  else dec.data.get("answer") == "yes" and dec.data["roll"] < dec.data["limit"])):
        out.append(f"event {e.id}: deal without the receiver's own earlier rolled yes to this offer")
    if d["ok"] and (mind.data.get("offered") != ["yes"] or "withheld" in basis):
        out.append(f"event {e.id}: deal moved goods on an answer that wasn't the offered yes")
    if not d["ok"] and not d.get("why"):
        out.append(f"event {e.id}: a deal that moved nothing says no reason")
    return out


def _dialogue_deal_violations(events: list[Event], e: Event, possessed=None) -> list[str]:
    """Universal dialogue deal: settled only from a `deal_quote` ask after an `agree` receipt by the player."""
    d, out = e.data, []
    if not all(type(p) is int and 0 <= p < e.id for p in e.parents):
        return [f"event {e.id}: deal malformed parents {e.parents}"]
    cited = [events[p] for p in e.parents]
    goods = tuple((events[0].data["population"].get("stakes", {}).get("goods") or {}).get("items", ()))
    gift = (_SIN.QUESTION_GIFTS and d.get("gets") == {}  # Engine 156 (P0-3b): a gift put as a question (its decision's
            and any(c.kind == "mind_decide" and (c.data.get("act") or {}).get("act") == "gives" for c in cited))  # act)
    sides_ok = (offer_side_ok(d.get("gives"), goods) and offer_side_ok(d.get("gets"), goods)
                and not offer_empty(d["gives"]) and (gift or not offer_empty(d["gets"])))
    if not sides_ok or e.actor != d.get("from") or d.get("to") == possessed or d.get("from") == d.get("to"):
        return [f"event {e.id}: deal {d}"]
    said = next((c for c in cited if c.kind == "said"), None)
    ask = next((c for c in cited if c.kind == "ask" and c.data.get("action") == DEAL_QUOTE), None)
    yes = next((c for c in cited if c.kind == "receipt" and c.actor == d["from"]
                and c.data.get("action") == "agree" and c.data.get("ok") and c.data.get("to") == d["to"]), None)
    if said is None or "move" in said.data or said.actor != d["from"] or said.data.get("with") != d["to"] \
            or ask is None or yes is None or yes.id < ask.id or ask.actor != d["to"] or ask.data.get("to") != d["from"] \
            or ask.data.get("gives") != d["gives"] or ask.data.get("gets") != d["gets"]:
        out.append(f"event {e.id}: dialogue deal without the buyer's yes to the villager's deal_quote")
    mind = _e154_event(events, ask.parents[0], ask.id) if ask is not None and ask.parents else None
    mind = mind if mind is not None and mind.kind == "mind_answer" else None
    basis = (mind.data.get("deal") or {}) if mind is not None else {}
    if mind is None or mind.actor != d["to"] or mind.data.get("offered") != ["yes"] or "withheld" in basis \
            or basis.get("move") != DEAL_MOVE or basis.get("gives") != d["gives"] or basis.get("gets") != d["gets"] \
            or (said is not None and said.id not in mind.parents):
        out.append(f"event {e.id}: dialogue deal without the listener's offered yes")
    dec = next((c for c in cited if c.kind == "mind_decide"), None)
    if dec is None or dec.id != basis.get("decided") or dec.actor != d["to"] or dec.data.get("with") != d["from"] \
            or dec.data.get("move") != DEAL_MOVE or dec.data.get("gives") != d["gives"] \
            or dec.data.get("gets") != d["gets"] or (mind is not None and dec.id >= mind.id) \
            or _field(dec, "answer") != "yes":
        out.append(f"event {e.id}: dialogue deal without the listener's earlier yes decision")
    if not d.get("ok") and not d.get("why"):
        out.append(f"event {e.id}: a deal that moved nothing says no reason")
    return out


def contract_violations(sim: Sim) -> list[str]:
    """contract-1: the promises the state holds. None in a world without the stake. Each record was opened by a
    `contract` event with these parties and clauses, between two different bodies, and still has a clause open; a
    clause is of a known kind, between the record's two parties, and its settled state cites the event that settled
    it: a `deal` or a `kept` for done, a `breach` for broken. G2: a `come` clause, only with `vows` and alone in its
    record, hands nothing over; every other clause hands something. An open clause's due time is a slot (a come's:
    any tick) not yet past, unless it is `owed` (no due time left). A `deliver` errand is the errand of an open clause its body owes its
    target. Engine 158 (F-B), under the key `work`: a `work` clause hands nothing over and holds its terms as made (a
    plot's source and its place, 1 to WORK_UNITS_MAX units, for one of the hirer's household other than the worker) and
    its units worked so far (`done`: at most its units, each the worker's `produce` at that source naming the clause,
    or (the player's own work_at) for that one, since the contract and by its due time, and none in two clauses or
    mends); a pay clause dated `after` a work clause is coin the hirer owes the worker, a slot after the work while
    both are open, and void only by that work clause's breach; a promise that `follows` a work clause owes, to the
    hirer (under "for", to whom the work was for), the food its units made, by a slot at least `window` off; a mend of
    broken work holds what its breach left and its own units; and a body out to do work (`hired`) is out on a live
    clause or mend of its own."""
    from .contracts import WORK_ROUTES, next_slot
    st, n, out = sim.state, len(sim.state["agents"]), []
    cfg = st.get("stakes", {}).get("contracts")
    recs = st.get("contracts", {}).get("open", [])
    errands = [(a["id"], a["override"]) for a in st["agents"] if (a["override"] or {}).get("do") == "deliver"]
    if cfg is None:
        return ["contracts in a world whose stakes have none"] if "contracts" in st or errands else []
    ends = {"done": ("deal", "kept", "plea"), "broken": ("breach",),  # contract-3: a lend's food moved in its plea
            "void": ("breach",)}  # plans-2a: the player's half of a meeting the villager broke, and only that
    later = sim._later_counts()  # Engine 157 (P1-2, LATER_GOODS): what a promised part may count, the world's goods too
    route = WORK_ROUTES.get(cfg.get("work")) if type(cfg.get("work")) in (int, str) else None  # Engine 158 (F-B)
    seen: dict = {}  # Engine 158: each produce counted toward work, and where
    for r in recs:
        ev = sim.events[r["id"]] if type(r["id"]) is int and 0 <= r["id"] < len(sim.events) else None
        ok = (ev is not None and ev.kind == "contract" and ev.data["parties"] == r["parties"] and ev.tick == r["made"]
              and len(r["parties"]) == 2 and r["parties"][0] != r["parties"][1]
              and all(type(i) is int and 0 <= i < n for i in r["parties"])
              and any(c["state"] == "open" for c in r["clauses"]))
        for i, c in enumerate(r["clauses"] if ok else []):
            come = c["kind"] == "come"  # G2: a promise to come hands nothing over and falls due at a bedtime
            work = c["kind"] == "work"  # Engine 158 (F-B): neither does a promise of work
            if "tw" in c:  # two-way: the player's own word, by its own rule
                ok = ok and _tw_ok(sim, r, i, ev) and c["state"] in ("open", "done", "broken")
            else:
                ok = ok and c["kind"] in KINDS and {c["by"], c["to"]} == set(r["parties"]) \
                    and offer_side_ok(c["what"], later[len(COUNTS):]) \
                    and offer_empty(c["what"]) == (come or work) and (not come or (cfg.get("vows") == 1 and (
                        len(r["clauses"]) == 1 or _mine_ok(r["clauses"], cfg))))
                ok = ok and ("mine" not in c or (c is r["clauses"][-1] and _mine_ok(r["clauses"], cfg))) \
                    and (c["state"] != "void" or (c.get("mine") == 1 and r["clauses"][0]["state"] == "broken"
                                                  and c["event"] == r["clauses"][0]["event"])
                         or ("after" in c and _after_ok(r, c, route, next_slot)
                             and r["clauses"][c["after"]]["state"] == "broken"
                             and c["event"] == r["clauses"][c["after"]]["event"]))
                ok = ok and (not work or _work_ok(sim, r, i, ev, route, seen)) \
                    and ("after" not in c or _after_ok(r, c, route, next_slot))
            if "tw" not in c and not work and ("at" in c or "place" in c or "time" in c):  # plans-1: a come's slots, only with `plans`: a time, a place
                # of the map, and (plan-hours) the time of day the words named, whose window holds the time
                # (plans-2b: and a promise to bring's, only with `plans_bring`)
                ok = ok and (come or cfg.get("plans_bring") == 1) and cfg.get("plans") == 1 and type(c.get("at")) is int \
                    and ("time" not in c or (c["time"] in PLAN_WINDOW and PLAN_WINDOW[c["time"]][0]
                                             <= c["at"] % TICKS_PER_DAY < PLAN_WINDOW[c["time"]][1])) \
                    and (c["state"] != "open" or c["due"] == c["at"] + PLAN_WAIT) \
                    and ("place" not in c or (c["place"] in PLAN_PLACES and c["place"] in sim.map["places"]))
            if c["state"] == "open":
                ok = ok and type(c["due"]) is int and (come or "at" in c or c["due"] % TICKS_PER_DAY in SLOTS) and c["event"] is None \
                    and (c["due"] >= st["tick"] - 1 or c.get("owed") == 1) and ("tw" in c or counts_ok(c["what"], later))
            else:
                ok = ok and c["state"] in ends and type(c["event"]) is int and 0 <= c["event"] < len(sim.events) \
                    and sim.events[c["event"]].kind in ends[c["state"]]
        if ok and "follows" in ev.data:  # Engine 158 (F-B): the food a work clause's units made, promised on
            ok = _follows_ok(sim, r, ev, route, cfg)
        if not ok:
            out.append(f"contract {r}")
    for m in st.get("contracts", {}).get("mending", []):  # Engine 158: a mend of broken work, and its units
        if "work" in m and not _work_mend_ok(sim, m, route, seen):
            out.append(f"mending {m}")
    for a in st["agents"]:  # Engine 158: a body out to do work is out on a live promise of its own
        if "hired" in a and not _hired_ok(sim, a, recs):
            out.append(f"agent {a['id']} hired {a['hired']}")
    for aid, ov in errands:
        r = next((r for r in recs if r["id"] == ov["contract"]), None)
        c = r["clauses"][ov["clause"]] if r is not None and 0 <= ov["clause"] < len(r["clauses"]) else None
        if c is None or c["state"] != "open" or c["by"] != aid or c["to"] != ov["target"]:
            out.append(f"agent {aid} deliver errand {ov} with no open clause")
    return out


def _work_ok(sim: Sim, r: dict, i: int, ev: Event, route, seen: dict) -> bool:
    """Engine 158 (F-B): work clause `i` of record `r` (made by contract `ev`), as contract_violations reads it."""
    from .contracts import WORK_UNITS_MAX
    c, made, agents, events = r["clauses"][i], ev.data["clauses"], sim.state["agents"], sim.events
    m = made[i] if i < len(made) else {}
    src = sim.source(c.get("source"))
    rows = (sim._work() or {}).get("sources", {})
    row = rows.get(src["kind"]) if src is not None else None
    units, done, fr = c.get("units"), c.get("done"), c.get("for")
    if route is None or row is None or "good" in row or c.get("place") != row["place"] \
            or any(c.get(k) != m.get(k) for k in ("by", "to", "kind", "for", "source", "place", "units")) \
            or m.get("done") != [] or c["by"] != ev.data.get("with") or c["to"] != ev.actor \
            or not (type(units) is int and 1 <= units <= WORK_UNITS_MAX and type(done) is list and len(done) <= units
                    and (c["state"] != "done" or len(done) == units)
                    and type(fr) is int and 0 <= fr < len(agents) and fr != c["by"]
                    and fr in sim.state["families"][agents[c["to"]]["family"]]["members"]):
        return False
    return _units_ok(events, done, c["by"], c["source"], (r["id"], i), fr, r["made"], c["due"], seen)


def _units_ok(events, done, by, sid, key, fr, since, until, seen) -> bool:
    """Engine 158: units counted toward work `key`: each `by`'s produce at source `sid` naming `key` (or, the player's
    work_at, for `fr`), from tick `since` to `until`, and in no other clause or mend."""
    for p in done:
        e = events[p] if type(p) is int and 0 <= p < len(events) else None
        if e is None or e.kind != "produce" or e.actor != by or e.data.get("source") != sid or p in seen \
                or not since <= e.tick <= until \
                or ((e.data.get("contract"), e.data.get("clause")) != key and e.data.get("for") != fr):
            return False
        seen[p] = key
    return True


def _after_ok(r: dict, c: dict, route, next_slot) -> bool:
    """Engine 158 (PC-5): a pay clause dated after work clause `after`: coin the hirer owes the worker, due a slot
    after the work while both are open."""
    j = c["after"]
    w = r["clauses"][j] if type(j) is int and 0 <= j < len(r["clauses"]) else None
    return route is not None and w is not None and w["kind"] == "work" and c["kind"] == "hand" \
        and (c["by"], c["to"]) == (w["to"], w["by"]) and set(c["what"]) <= {"coin"} \
        and ("open" not in (c["state"], w["state"]) or c["state"] != w["state"] or c["due"] == next_slot(w["due"], TICKS_PER_DAY)) \
        and (w["state"] != "broken" or (c["state"] == "void" and c["event"] == w["event"]))


def _follows_ok(sim: Sim, r: dict, ev: Event, route, cfg: dict) -> bool:
    """Engine 158 (F-B, F1.1a, F1.1d; PC-4b): a promise that follows a work clause, kept (`kept`) or made good
    (`mended`, its last parent): one `hand` the worker owes of the food its units made, to the hirer or under "for"
    to whom it was for, dated by a slot at least `window` off."""
    events, d = sim.events, ev.data
    cid, i = d["follows"] if isinstance(d["follows"], list) and len(d["follows"]) == 2 else (None, None)
    con = events[cid] if type(cid) is int and 0 <= cid < ev.id else None
    wc = con.data["clauses"][i] if con is not None and con.kind == "contract" and type(i) is int \
        and 0 <= i < len(con.data["clauses"]) else None
    end = events[ev.parents[-1]] if ev.parents and type(ev.parents[-1]) is int and 0 <= ev.parents[-1] < ev.id else None
    if route is None or wc is None or wc["kind"] != "work" or end is None or end.kind not in ("kept", "mended") \
            or (end.data.get("contract"), end.data.get("clause")) != (cid, i) or len(d["clauses"]) != 1:
        return False
    done = end.data.get("produce", []) if end.kind == "kept" else \
        events[end.data["breach"]].data.get("done", []) + end.data.get("produce", [])
    food = sum(events[p].data.get("food", 0) for p in done if type(p) is int and 0 <= p < ev.id)
    c, to = d["clauses"][0], wc["for"] if route == "for" else wc["to"]
    window = {**CONTRACT_DEFAULTS, **cfg}["window"]
    return food >= 1 and len(r["clauses"]) == 1 and c["kind"] == "hand" and (c["by"], c["to"]) == (wc["by"], to) \
        and c["what"] == {"food": food} and c["due"] % TICKS_PER_DAY in SLOTS and c["due"] >= ev.tick + window \
        and d["parties"] == [to, wc["by"]] and ev.actor == to and d.get("with") == wc["by"] \
        and (r["clauses"][0]["by"], r["clauses"][0]["to"]) == (c["by"], c["to"])


def _work_mend_ok(sim: Sim, m: dict, route, seen: dict) -> bool:
    """Engine 158: a mend of broken work holds what its breach left and the units worked toward it since."""
    events = sim.events
    b = events[m["breach"]] if type(m.get("breach")) is int and 0 <= m["breach"] < len(events) else None
    con = events[b.data["contract"]] if b is not None and b.kind == "breach" else None
    wc = con.data["clauses"][b.data["clause"]] if con is not None else None
    if route is None or wc is None or wc["kind"] != "work" or m["work"] != b.data.get("units") \
            or not (type(m["work"]) is int and 1 <= m["work"]) or type(m.get("done")) is not list \
            or len(m["done"]) >= m["work"] or b.data.get("mend") != 1:
        return False
    return _units_ok(events, m["done"], b.actor, wc["source"], (con.id, b.data["clause"]), None, b.tick,
                     sim.state["tick"], seen)


def _hired_ok(sim: Sim, a: dict, recs: list) -> bool:
    """Engine 158: what a body out to do work (`hired`) is out on: an open work clause of its own, at its source for
    whom it is for; or a mend of its own broken work, which a `mend_due` of its set out on."""
    h, events = a["hired"], sim.events
    if not isinstance(h, dict):
        return False
    if "breach" in h:
        m = next((m for m in sim.state.get("contracts", {}).get("mending", []) if m.get("breach") == h["breach"]), None)
        b = events[h["breach"]] if m is not None and "work" in m else None
        wc = events[b.data["contract"]].data["clauses"][b.data["clause"]] if b is not None else None
        e = events[h["event"]] if type(h.get("event")) is int and 0 <= h["event"] < len(events) else None
        return wc is not None and b.actor == a["id"] and set(h) == {"breach", "source", "for", "event"} \
            and (h["source"], h["for"]) == (wc["source"], wc["for"]) and e is not None and e.kind == "mend_due" \
            and e.actor == a["id"] and e.data.get("breach") == b.id
    r = next((r for r in recs if r["id"] == h.get("contract")), None)
    c = r["clauses"][h["clause"]] if r is not None and type(h.get("clause")) is int \
        and 0 <= h["clause"] < len(r["clauses"]) else None
    return c is not None and c["kind"] == "work" and c["state"] == "open" and c["by"] == a["id"] \
        and set(h) == {"contract", "clause", "source", "for"} and (h["source"], h["for"]) == (c["source"], c["for"])


def _tw_ok(sim: Sim, r: dict, i: int, ev: Event) -> bool:
    """The live debt keeps its booked direction, goods and window, including the reciprocal meeting half."""
    clauses, made = r["clauses"], ev.data["clauses"]
    if len(clauses) != len(made) or len(clauses) not in (1, 2):
        return False
    c = clauses[i]
    if any(c.get(k) != made[i].get(k) for k in ("by", "to", "what", "kind", "place", "owner", "tw", "mine")):
        return False
    if len(clauses) == 2 and (not sim._talk_params()["sayback"] or "confirmed" not in ev.data
                              or not _meeting_ok(clauses)):
        return False
    at, due = c.get("at"), c.get("due")
    return sim._talk_params().get("twoway") == 1 and c["by"] == ev.data["parties"][i] \
        and {c["by"], c["to"]} == set(r["parties"]) and c["kind"] in ("come", "hand") \
        and counts_ok(c["what"], sim._counts()) and offer_empty(c["what"]) == (c["kind"] == "come") \
        and len(c["what"]) <= 1 and set(c["what"]) <= set(TW_GOODS) \
        and c["tw"] in TW_WINDOWS and type(at) is int and type(due) is int and at < due \
        and (c["tw"] != "hour" or (at % HOUR_TICKS == 0 and due == at + PLAN_WAIT)) \
        and (c["tw"] != "day" or due - at <= TICKS_PER_DAY) and (c.get("mine", 0) == i) \
        and ("place" not in c or c["place"] in sim.map["places"])


def _mine_ok(clauses, cfg) -> bool:
    """plans-2a: a promise to come holds a second clause only under `plans_mine`: the player's half, a come the
    other way at the same place and, while both are open, the same time."""
    return cfg.get("plans_mine") == 1 and _meeting_ok(clauses, cfg.get("plans_bring") == 1)


def _meeting_ok(clauses, bring=False):
    if len(clauses) != 2:
        return False
    v, c = clauses
    if "mine" in v or c.get("mine") != 1 or c["kind"] != "come" or (c["by"], c["to"]) != (v["to"], v["by"]) \
            or not (v["kind"] == "come" or (bring and v["kind"] == "hand")):
        return False
    return "place" in v and c.get("place") == v["place"] \
        and ("open" not in (v["state"], c["state"]) or v["state"] != c["state"] or (c["at"], c["due"]) == (v["at"], v["due"]))


def _mine_made(d, mind, events) -> bool:
    """plans-2a: the player's half as a promise to come is made with it: under `plans_mine`, the villager's clause
    the other way, with the mark, at a place the player's own line names."""
    cfg = events[0].data.get("population", {}).get("stakes", {}).get("contracts") or {}
    v, c = d["clauses"]
    return cfg.get("plans_mine") == 1 and "place" in v and "at" in v \
        and c == {**v, "by": v["to"], "to": v["by"], "mine": 1} and plan_named(v["place"], mind.data.get("line", ""))


def _bring_made(e, events) -> bool:
    """plans-2b: a promise to bring a villager made is re-derived from the log: under `plans_bring`, it cites its own
    reply to the player's body, which handed nothing over, and the `bring` reading of that reply; the reading's giver
    is the villager, its good food or coin, named by the reply or else by the line, nothing asked back, the count 1 unless the two
    lines say 2 or 3; its clause is a `hand` of that, with plans' place (the reading's, named in the two lines) and
    time (in the window of the reading's time of day, on its day), due an hour after, or with neither, due at a
    dusk under two days off. With a second clause, the player's half as a meeting's (2a)."""
    d = e.data
    pop = events[0].data.get("population", {})
    cfg = pop.get("stakes", {}).get("contracts") or {}
    cited = [events[p] for p in e.parents if type(p) is int and 0 <= p < len(events)]
    if len(cited) != 2 or cfg.get("plans_bring") != 1 or cfg.get("plans") != 1:
        return False
    rep, mind = cited
    names = [a["name"] for a in pop.get("agents", [])]
    if rep.kind != "reply" or rep.id != d["bring"] or rep.actor != e.actor or rep.data.get("with") != d["with"] \
            or rep.data.get("gives", "nothing") != "nothing" or mind.kind != "mind_bring" or mind.actor != e.actor \
            or mind.data.get("reply") != rep.id or d.get("proposed") != 1 or d["parties"] != [e.actor, d["with"]] \
            or len(d["clauses"]) not in (1, 2) or not 0 <= e.actor < len(names):
        return False
    says, line, good = rep.data["says"], mind.data.get("line", ""), _field(mind, "what")
    n = bring_count(_field(mind, "count"), line, says)
    if _field(mind, "giver") != names[e.actor] or good not in BRING_WORDS or good not in bring_named(line, says) \
            or _field(mind, "back") != BRING_BACK[0] or n is None:
        return False
    # Steering 2026-12-09 07:07Z: never beside a clause that still stands between the two, so the same coin or food
    # is never on the record twice (an earlier contract of theirs has every clause kept or broken by now; the
    # player's half of a meeting the villager broke is void with it)
    for old in events[:e.id]:
        if old.kind != "contract" or set(old.data["parties"]) != set(d["parties"]):
            continue
        ended = {x.data["clause"]: x.kind for x in events[old.id + 1:e.id]
                 if x.kind in ("kept", "breach") and x.data.get("contract") == old.id}
        if any(oc.get("state") == "open" and j not in ended and not (oc.get("mine") and ended.get(0) == "breach")
               for j, oc in enumerate(old.data["clauses"])):
            return False
    c = d["clauses"][0]
    if {k: v for k, v in c.items() if k not in ("due", "at", "place", "time")} != {
            "by": e.actor, "to": d["with"], "kind": "hand", "what": {good: n}, "state": "open", "event": None}:
        return False
    held, r3 = _plan_fields(mind, rep)  # R3: as the engine held the reading, a day or time its words don't carry dropped
    if not r3:
        return False
    word, days, today = held["time"], PLAN_DAY.get(held["day"], 0), e.tick // TICKS_PER_DAY
    if days is None:
        return False
    if "at" not in c:
        return "place" not in c and "time" not in c and len(d["clauses"]) == 1 and c["due"] % TICKS_PER_DAY == BRING_SLOT \
            and PLAN_TIME.get(word) is None and 0 < c["due"] - e.tick < 2 * TICKS_PER_DAY + (days * TICKS_PER_DAY)
    at = c["at"]
    named = PLAN_TIME.get(word) is not None and type(at) is int and c.get("time") == word \
        and PLAN_WINDOW[word][0] <= at % TICKS_PER_DAY < PLAN_WINDOW[word][1] \
        and at // TICKS_PER_DAY - today in ((1,) if days else (0, 1))
    if type(at) is not int or at <= e.tick or c["due"] != at + PLAN_WAIT \
            or ("place" in c and (c["place"] != _field(mind, "where") or not plan_named(c["place"], line, says))) \
            or not (named or ("place" in c and "time" not in c and at - e.tick < TICKS_PER_DAY // 2)):
        return False
    if len(d["clauses"]) == 2:
        m = d["clauses"][1]
        return cfg.get("plans_mine") == 1 and "place" in c and plan_named(c["place"], line) \
            and m == {"by": c["to"], "to": c["by"], "kind": "come", "what": {}, "due": c["due"], "state": "open",
                      "event": None, "at": at, "place": c["place"], **({"time": c["time"]} if "time" in c else {}), "mine": 1}
    return True


def _field(mind, key):
    """A key of a mind event's recorded reply, or None."""
    import json
    try:
        out = json.loads(mind.mind["raw_output"])
        return out.get(key) if isinstance(out, dict) else None
    except (ValueError, AttributeError, TypeError, RecursionError):
        return None


def _plan_fields(mind, rep) -> tuple[dict, bool]:
    """R3: a plan reading's fields (come, where, day, time) as the engine held them: the reading's own, with a day or
    a time of day its two lines don't carry dropped (contracts.plan_anchor, at the hour the reply was said); and
    whether the reading's logged `unsaid` names exactly those."""
    out = {k: _field(mind, k) for k in ("come", "where", "day", "time")}
    if rep is None or rep.kind != "reply":
        return out, "unsaid" not in mind.data
    held, unsaid = plan_anchor(out, mind.data.get("line", ""), rep.data.get("says", ""),
                               (rep.tick % TICKS_PER_DAY) * 24 // TICKS_PER_DAY, day_number(rep.tick, TICKS_PER_DAY))
    return held, mind.data.get("unsaid", []) == unsaid


TW_SLOT_WHY = ("terms", "place", "day", "past", "late", "asleep", "away")  # two-way's unheld reasons once its slots are read
# Engine 154 (review of round 5): the reasons a mixed reading (_tw_mixed) can be unheld for. With acts (unified) it is
# unheld "mixed" right after the hold's own check, before any dispatch or draft; without, a line's repayment and
# reversed ask come first (TwoWay._tw_land). Any other reason for such a reading is a violation.
TW_MIXED_REASONS = {True: ("released", _SW.TW_MIXED_WHY),
                    False: ("released", "repayment", "request", _SW.TW_MIXED_WHY)}
# What an answer to a line that held nothing can carry (Sim._request's "bring" unheld and "unheld" branches, then
# Sim._commit): never `offered`, `deal`, `typed` or `declare` (its menu is empty: declare.menu on an unheld occasion)
UNHELD_ANSWER_DATA = ("kind", "filed", "agenda", "tell", "asks", "asks_of")
# What no mixed reading may lead to, however far down: a quote's decision, an ask, a sale, a trade, a gift or any other
# transfer, a contract, a relay (review of round 5)
MIXED_NEVER = ("mind_decide", "mind_bring", "ask", "deal", "offered", "receipt", "handed", "took", "sell", "sell_good",
               "contract", "tell")


def _tw_speech_hold(events, speech, listener):
    """The possess under which the player typed this exact line to the listener."""
    if not speech.parents or type(speech.parents[0]) is not int or not 0 <= speech.parents[0] < speech.id \
            or "move" in speech.data or not isinstance(speech.data.get("text"), str):
        return None
    act = events[speech.parents[0]]
    if act.kind != "act" or act.origin != "player" or act.actor != speech.actor or act.data.get("action") != "say" \
            or act.data.get("target") != listener or act.data.get("text") != speech.data["text"] \
            or act.tick != speech.tick or not act.parents:
        return None
    hold = act.parents[0]
    if type(hold) is int and 0 <= hold < act.id and events[hold].kind == "possess" and events[hold].actor == speech.actor:
        return hold


def _tw_terms(events, line, mind, listener, unified=False, allow_sleep=False):
    """Rebuild the filing window from genesis and wake events, independent of the logged draft or decision."""
    pop, world = events[0].data["population"], events[0].data["map"]["places"]
    agents = {}
    for i in (line.actor, listener):
        if type(i) is not int or not 0 <= i < len(pop["agents"]):
            return None
        a = pop["agents"][i]
        history = (events[j] for j in range(line.id - 1, -1, -1) if events[j].actor == i)
        wake = next((x for x in history if x.kind == "wake"), None)
        if not wake:
            return None
        up = wake.tick
        if wake.data.get("free"):
            rhythm = next((x for x in history if x.kind == "day_rhythm"), None)
            if rhythm is None:
                return None
            up = max(up, rhythm.data["wake_tick"])
        agents[i] = {**a, "home": pop["families"][a["family"]]["home"], "asleep": False,
                     "sleep_tick": up + Sim._awake_ticks(a)}
    o, w = agents[line.actor], agents[listener]
    talk = {**TALK_DEFAULTS, **pop.get("stakes", {}).get("talk", {})}
    deals = bool(mind.data.get("attempt") == INTERPRET_LINE and talk["acts"] and talk["sayback"] and talk["buy"])
    rd = parse(mind.mind["raw_output"], places(o["name"], w["name"], world), deals=deals, line=_e155_line(events, mind))
    if not rd or rd != mind.data.get("read") or rd["sure"] != "clear" or rd["act"] not in ("promises", "proposes"):
        return None
    if _tw_mixed(events, mind, rd):  # Engine 154: a line that also asks or promises something more drafts neither half
        return None
    cfg = {**CONTRACT_DEFAULTS, **pop["stakes"]["contracts"]}
    goods = (*COUNTS, *pop["stakes"].get("goods", {}).get("items", ()))
    free_id = line.actor if pop.get("stakes", {}).get("hold", {}).get("free") else None
    clauses, r3 = tw_draft(o, w, rd, line.data["text"], line.tick, line.tick, world, cfg, True, goods, unified,
                           free_id=free_id)
    if isinstance(clauses, str):
        if allow_sleep and clauses in ("asleep", "away") and (
                (rd["act"], rd["by"], rd["what"]) == ("proposes", "listener", "visit") or reciprocal_meeting(rd)):
            if tw_sleep_clash(w, o, rd, line.data["text"], line.tick, line.tick, world,
                              clauses, reciprocal_meeting(rd), free_id=free_id) is not None:
                return agents, rd, None, r3
        if allow_sleep and clauses == "terms" and reciprocal_meeting(rd):
            if tw_untimed_meeting(w, o, rd, line.data["text"], line.tick, line.tick, world, free_id=free_id) is not None:
                return agents, rd, None, r3
        return None
    return agents, rd, clauses, r3


def _tw_decision(events, decision, con=None):
    """Only the listener's private decision on this exact future request can book its delivery."""
    if decision.kind != "mind_decide" or decision.origin != "mind" or len(decision.parents) != 2 \
            or not all(type(i) is int and 0 <= i < decision.id for i in decision.parents):
        return False
    line, mind = (events[i] for i in decision.parents)
    d, who = decision.data, decision.actor
    stakes = events[0].data["population"].get("stakes", {})
    talk = stakes.get("talk", {})
    if not (talk.get("acts") and talk.get("sayback") and talk.get("twoway") and "contracts" in stakes
            and talk.get("consent") == "private" and decision.mind
            and line.kind == "said" and line.origin == "rule" and _tw_speech_hold(events, line, who) is not None
            and line.actor == d.get("with") and line.data.get("with") == who == mind.actor
            and mind.kind == "mind_interpret" and mind.origin == "mind" and mind.parents == [line.id]
            and mind.data.get("line") == line.id and mind.data.get("attempt") == INTERPRET_LINE
            and mind.data.get("speaker") == line.actor and mind.data.get("listener") == who
            and line.id < mind.id and line.tick == mind.data.get("filed") == mind.tick == decision.tick
            and mind.mind and isinstance(mind.mind.get("raw_output"), str)
            and mind.mind.get("finish_reason") not in ("error", "late", "length")
            and d.get("move") == "asks_later" and d.get("attempt") in LINE_ATTEMPTS
            and not _tw_released(events, line, con.id if con else decision.id)):
        return False
    draft = _tw_terms(events, line, mind, who, unified=True)
    if not draft:
        return False
    agents, rd, clauses, r3 = draft
    act = from_interpret(rd, agents[line.actor]["name"], agents[who]["name"], events[0].data["map"]["places"])
    if not act or act["act"] != "asks" or act["when"] != "later" or act != mind.data.get("act") or act != d.get("act"):
        return False
    if con is None:
        return True
    return (con.origin == "rule" and con.tick == decision.tick and con.actor == who and decision.id < con.id
            and con.parents == [line.id, mind.id, decision.id] and _field(decision, "answer") == "yes"
            and decision.mind.get("finish_reason") not in ("error", "late", "length")
            and con.data == {"parties": [who, line.actor], "with": line.actor, "clauses": clauses,
                             "twoway": mind.id, "proposed": 1, "said": line.data["text"], **r3}
            and not any(x.kind in ("contract", "ask", "unheld") and line.id in x.parents
                        for x in events[line.id + 1:con.id]))


def _tw_confirmed(events: list[Event], con: Event) -> bool:
    """The same hold answered this exact, still live question once, in words. Check even across Checker steps."""
    if len(con.parents) != 4 or not all(type(i) is int and 0 <= i < con.id for i in con.parents):
        return False
    line, mind, ask, yes = (events[i] for i in con.parents)
    if _SW.SAYBACK_CHIP_OK and yes.kind == "act":  # Engine 155: the agree chip, not a typed yes
        return _tw_chip_confirmed(events, con)
    if ask.kind != "ask" or ask.data.get("action") != "sayback" or len(ask.parents) != 3 \
            or yes.kind != "mind_yesno" or len(yes.parents) != 2:
        return False
    d = con.data
    if not all(type(i) is int and 0 <= i < ask.id for i in ask.parents) \
            or not all(type(i) is int and 0 <= i < yes.id for i in yes.parents):
        return False
    reply, said = events[ask.parents[2]], events[yes.parents[0]]
    if not (line.kind == said.kind == "said" and line.actor == said.actor == ask.data.get("to")
            and line.data.get("with") == said.data.get("with") == ask.actor == mind.actor == reply.actor == yes.actor
            and line.id < mind.id < reply.id < ask.id < said.id < yes.id and ask.tick < said.tick
            and ask.origin == reply.origin == con.origin == line.origin == said.origin == "rule"
            and ask.parents[:2] == [line.id, mind.id] and line.tick == mind.tick == reply.tick == ask.tick
            and mind.kind == "mind_interpret" and mind.origin == "mind" and mind.parents == [line.id]
            and mind.id == d.get("twoway") and mind.data.get("attempt") == INTERPRET_LINE
            and mind.data.get("line") == line.id and mind.data.get("filed") == line.tick
            and mind.data.get("speaker") == line.actor and mind.data.get("listener") == ask.actor
            and reply.kind == "reply" and reply.parents == [mind.id] and not reply.data.get("apart")
            and reply.data.get("with") == line.actor and said.tick == yes.tick == con.tick
            and yes.origin == "mind" and yes.parents[1] == yes.data.get("ask") == ask.id
            and yes.data.get("with") == line.actor and yes.id == d.get("confirmed")
            and yes.data.get("attempt") == YESNO_ATTEMPT and yes.data.get("read") == _field(yes, "answer") == "yes"
            and all(m.mind and isinstance(m.mind.get("raw_output"), str)
                    and m.mind.get("finish_reason") not in ("error", "late", "length") for m in (mind, yes))):
        return False
    hold = _tw_speech_hold(events, line, ask.actor)
    if hold is None or _tw_speech_hold(events, said, ask.actor) != hold or _tw_released(events, line, con.id):
        return False
    if any((x.kind == "sayback_closed" and ask.id in x.parents) or
           (x.kind == "contract" and (ask.id in x.parents or yes.id in x.parents or x.data.get("confirmed") == yes.id))
           for x in events[ask.id + 1:con.id]):
        return False
    built = _tw_sayback_ask(events, line, mind, ask.actor, ask.tick)
    if not built:
        return False
    (agents, rd, clauses, r3), want = built
    if clauses != d["clauses"] or "proposed" in d:
        return False
    o, w = agents[line.actor], agents[ask.actor]
    c = clauses[0]
    prompt = sayback_prompt(o["name"], w["name"], want["question"], said.data["text"])
    return (con.actor == c["by"] and d.get("with") == c["to"] and d.get("parties") == [c["by"], c["to"]]
            and d.get("said") == line.data["text"] and d.get("unsaid") == r3.get("unsaid")
            and reply.data.get("says") == want["question"] and yes.mind.get("prompt_hash") == prompt_hash(prompt)
            and con.tick < want["until"] and ask.data == want)


def _tw_chip_confirmed(events: list[Event], con: Event) -> bool:
    """Engine 155 (sim_twoway.SAYBACK_CHIP_OK): a say-back booking confirmed by the player's `agree` chip (TwoWay.
    _tw_finish), held as _tw_confirmed holds a typed one: [line, reading, ask, chip], the chip the body's own `agree` to
    the asker under the hold the line was said under, in the booking's tick, while the ask stood and its line held; the
    ask exactly the one its line and reading ask, never settled before; the contract exactly that draft."""
    line, mind, ask, chip = (events[i] for i in con.parents)
    d = con.data
    if not (ask.kind == "ask" and ask.data.get("action") == "sayback" and len(ask.parents) == 3
            and all(type(i) is int and 0 <= i < ask.id for i in ask.parents) and ask.parents[:2] == [line.id, mind.id]):
        return False
    reply = events[ask.parents[2]]
    hold = _tw_speech_hold(events, line, ask.actor)
    if not (line.kind == "said" and line.actor == ask.data.get("to") == chip.actor
            and line.data.get("with") == ask.actor == mind.actor == reply.actor
            and line.id < mind.id < reply.id < ask.id < chip.id and line.tick == mind.tick == reply.tick == ask.tick
            and ask.tick < chip.tick == con.tick and ask.origin == reply.origin == con.origin == line.origin == "rule"
            and mind.kind == "mind_interpret" and mind.origin == "mind" and mind.parents == [line.id]
            and mind.id == d.get("twoway") and mind.data.get("attempt") == INTERPRET_LINE
            and mind.data.get("line") == line.id and mind.data.get("filed") == line.tick
            and mind.data.get("speaker") == line.actor and mind.data.get("listener") == ask.actor
            and reply.kind == "reply" and reply.parents == [mind.id] and not reply.data.get("apart")
            and reply.data.get("with") == line.actor and chip.kind == "act" and chip.origin == "player"
            and chip.data.get("action") == "agree" and type(chip.data.get("target")) is int
            and chip.data.get("target") == ask.actor and chip.id == d.get("confirmed")
            and mind.mind and isinstance(mind.mind.get("raw_output"), str)
            and mind.mind.get("finish_reason") not in ("error", "late", "length")
            and hold is not None and chip.parents == [hold] and not _tw_released(events, line, con.id)):
        return False
    if any((x.kind == "sayback_closed" and ask.id in x.parents) or
           (x.kind == "contract" and (ask.id in x.parents or chip.id in x.parents or x.data.get("confirmed") == chip.id))
           for x in events[ask.id + 1:con.id]):
        return False
    built = _tw_sayback_ask(events, line, mind, ask.actor, ask.tick)
    if not built:
        return False
    (agents, rd, clauses, r3), want = built
    if clauses != d["clauses"] or "proposed" in d:
        return False
    c = clauses[0]
    return (con.actor == c["by"] and d.get("with") == c["to"] and d.get("parties") == [c["by"], c["to"]]
            and d.get("said") == line.data["text"] and d.get("unsaid") == r3.get("unsaid")
            and reply.data.get("says") == want["question"] and con.tick < want["until"] and ask.data == want)


def _tw_sayback_ask(events: list[Event], line: Event, mind: Event, listener: int, tick: int):
    """The say-back ask TwoWay._tw_land asks at `tick` for the player's line `line` to `listener`, from its reading
    `mind` (_tw_terms: the raw output reparsed, the draft tw_draft makes): (the draft, the ask's exact data: its question
    (tw_question), its terms (one `clause`, or `clauses` for two, never both), what R3 left `unsaid`, and `until`
    (sayback_until, read through the module)). None where that reading drafts nothing. Engine 154 (review of round 5):
    the one reconstruction both an ask (_tw_asked) and its confirmation (_tw_confirmed) are held to."""
    draft = _tw_terms(events, line, mind, listener)
    if not draft:
        return None
    agents, rd, clauses, r3 = draft
    c = clauses[0]
    terms = {"clauses": clauses} if len(clauses) == 2 else {"clause": c}
    question = tw_question(c, tick, agents, rd["act"] == "proposes", len(clauses) == 2)
    return draft, {"action": "sayback", "to": line.actor, "question": question, **terms, **r3,
                   "until": _SW.sayback_until(c["due"], tick)}


def _tw_unified(events: list[Event]) -> bool:
    """Whether the world reads a player's line into acts as well as promises (talk sayback and acts: TwoWay._tw_land)."""
    talk = {**TALK_DEFAULTS, **events[0].data["population"].get("stakes", {}).get("talk", {})}
    return bool(talk.get("sayback") and talk.get("acts"))


def _tw_mixed(events: list[Event], mind: Event, rd: dict) -> bool:
    """Engine 154: whether the reading `rd` of a player's line (its `mind_interpret` event `mind`) holds neither of its
    two things (sim_twoway.tw_mixed, read through the module: the reading's own `also`, never the line's words): in a
    say-back world only (a legacy reading has no `also`; a world without say-back keeps 153's rule by design). Such a
    line is unheld "mixed" before any draft, so no contract, say-back ask or declared come is ever booked from it."""
    talk = {**TALK_DEFAULTS, **events[0].data["population"].get("stakes", {}).get("talk", {})}
    return bool(talk.get("sayback") and mind.data.get("attempt") == INTERPRET_LINE and _SW.tw_mixed(rd))


def _tw_r3(e: Event, line: Event, read: dict, events: list[Event]) -> bool:
    """R3: a promise on the player's own word (a contract, or an `unheld` for its slots) holds no slot its line
    doesn't carry: its logged `unsaid` is what the lexicon drops from its reading (sim_twoway.tw_anchor, with the
    two names from the population), and its clause holds no place, hour or day that was dropped."""
    names = [a["name"] for a in events[0].data.get("population", {}).get("agents", [])]
    who = (line.actor, line.data.get("with"))
    if not read or not all(isinstance(x, int) and 0 <= x < len(names) for x in who):
        return False
    held, unsaid = tw_anchor(read, line.data.get("text", ""), names[who[0]], names[who[1]],
                             (line.tick % TICKS_PER_DAY) // HOUR_TICKS, day_number(line.tick, TICKS_PER_DAY))
    if e.data.get("unsaid", []) != unsaid:
        return False
    if e.kind != "contract":
        return True
    c = e.data["clauses"][0]
    return not ((held["where"] == NO_PLACE and "place" in c) or (held["hour"] == NO_PLACE and c.get("tw") == "hour")
                or (held["day"] == NO_PLACE and held["hour"] == NO_PLACE and c.get("tw") != "soon"))


SHORTS = ("fetched", "coin", "stall", "goods")  # 71: Contracts._short


def _vow_line(events: list[Event], rep) -> str | None:
    """vow-gate: the words of the player's line that a villager's `reply` answers, as its reading reads them (quoted
    and clipped, as the occasion holds them), or None where the reply answers no line the player said (an offer's
    sentence is the engine's, not a line)."""
    for p in (rep.parents if rep is not None else ()):
        rep_upto = rep.id if type(rep.id) is int and 0 <= rep.id <= len(events) else len(events)
        ans = _e154_event(events, p, rep_upto)
        for q in (ans.parents if ans is not None else ()):
            ans_upto = ans.id if type(ans.id) is int and 0 <= ans.id <= len(events) else len(events)
            said = _e154_event(events, q, ans_upto)
            if said is not None and said.kind == "said" and said.data.get("with") == rep.actor:
                return _quotable(said.data.get("text", ""), SAY_MAX)
    return None


def _voids(events: list[Event], e: Event, con: Event) -> int | None:
    """plans-2a, read from the log (Steering 2026-12-11 15:14Z): the player's half of a meeting that the villager's
    breach `e` leaves void. It is the contract's `mine` clause, other than the one broken, still open (no earlier
    kept or breach ends it, and no earlier breach voided it), unless the body stood at the place within the hour:
    then it is kept, alone, in the same tick (Contracts._mine_after "broke")."""
    cl = con.data["clauses"]
    j = next((k for k, x in enumerate(cl) if x.get("mine") == 1 and k != e.data["clause"]), None)
    if j is None or any(x.kind in ("kept", "breach") and x.parents[0] == con.id
                        and j in (x.data["clause"], x.data.get("voids")) for x in events[con.id + 1:e.id]):
        return None
    for x in events[e.id + 1:]:
        if x.tick != e.tick:
            break
        if x.kind == "kept" and x.parents[0] == con.id and x.data["clause"] == j and x.data.get("alone") == 1:
            return None
    return j


def promise_violations(events: list[Event], start: int = 0) -> list[str]:
    """contract-1, from the log alone: a `contract` cites the `deal` that moved its now sides and the receiver's
    rolled yes to an offer with a promise in it; a `kept` or a `breach` cites its contract, is the act of the one
    who owed the clause it names, to the one it was owed, of exactly what the clause holds; a clause ends once; a
    `breach` comes after the clause's due time (as the last `missed` moved it), never before, and of a clause left
    with no due time only for want of the goods ("couldn't" if it couldn't have had them, else "late"; a "couldn't"
    and only a "couldn't" carries why it couldn't, `short`); a `breach` names the player's half of a meeting that it
    leaves void, and only that (_voids); and a `mended` cites a `breach` of its actor's to the same one,
    hands over exactly what that left owed, gives back half its cost, and mends it once. And what the rules leave
    to the player (Review at #136; Steering 2026-12-03 23:50Z): a player's own word, the clause its body owes of a
    contract that body offered, is handed over only by the player's `settle` and has no `missed` (two-way: but a
    promise to bring to a place, waited out there alone with the goods, is owed past its hour, why "alone"); a clause its
    body owed before the player took it has, within IDLE_TICKS of the player's last order, no `kept` but by
    `settle` (held body, Steering 2026-12-12 00:58Z: but a come with an hour is kept by where the body stood, whoever
    holds it), no `missed` but why "held" (or, as the two-way bring, why "alone" once its hour is over) and no
    `breach` but one its nature had decided; and a `missed` says "held" only then. free-body: where the hold is free
    that hour never ends (_free_log)."""
    out = []
    whose, body, order = {}, None, 0  # by event id: whether a player held its actor, and for how long with no order
    if any(e.kind in ("kept", "breach", "missed", "mended") for e in events[start:]):
        for e in events:
            if e.kind in ("possess", "release"):
                body, order = (e.data.get("agent"), e.tick) if e.kind == "possess" else (None, order)
            elif e.kind == "act" and e.origin == "player":
                order = e.tick
            elif e.id >= start and e.kind in ("kept", "breach", "missed", "mended"):
                whose[e.id] = (body == e.actor, e.tick - order < IDLE_TICKS or _free_log(events))
    for e in events[start:]:
        d = e.data
        if e.kind in ("kept", "breach", "missed"):
            if not e.parents or not all(type(p) is int and 0 <= p < e.id for p in e.parents):
                out.append(f"event {e.id}: {e.kind} malformed parents {e.parents}")
                continue
            held, fresh = whose[e.id]
            con = events[e.parents[0]]  # contract-2: a promise a villager proposed is never a player's own word
            own = held and con.actor == e.actor and not con.data.get("proposed") and "declared" not in con.data
            by = events[e.parents[-1]]
            # typed-acts: or by the reading of its typed gift of exactly what it owed (typed_violations holds it to that)
            by_pay = (by.kind == "receipt" and by.data.get("why") == "paid" and by.actor == e.actor and by.parents
                      and type(by.parents[0]) is int and 0 <= by.parents[0] < by.id)
            by_rule = (by.kind, by.data.get("action")) != ("act", "settle") \
                and not (typed_gift(by) and by.data.get("with", by.data.get("speaker")) == e.actor) \
                and not (by_pay and ((events[by.parents[0]].kind, events[by.parents[0]].origin) == ("act", "player")
                                     or typed_gift(events[by.parents[0]]))) \
                and not (e.kind == "kept" and _e155_handover(events, by, e))
            # (player symmetry: or by the body's own give, a chip's or a typed one's, that paid the last of it;
            # Engine 155: or by the player's own handover that covered it, Deals._offer_gift)
            waits = own or (held and fresh)
            # plans-2a: the player's half of a meeting is judged by rule, by what the villager saw
            cl = con.data["clauses"][d["clause"]] if con.kind == "contract" \
                and type(d.get("clause")) is int and 0 <= d["clause"] < len(con.data["clauses"]) else {}
            ruled = e.kind in ("kept", "breach") and (cl.get("mine") == 1  # two-way: and a come on the player's own word
                                                      or (cl.get("tw") is not None and cl["kind"] == "come"))
            # held body (Steering 2026-12-12 00:58Z, 01:31Z; Review's repro reviews/repros/aimcomes-257/): a come with an
            # hour has no settle act. It is kept by where its debtor's body stood at the place within the hour (or by
            # the two together in it, where no place was named), whoever holds that body. A clause that hands goods
            # over is never kept by rule for a player
            ruled = ruled or (e.kind == "kept" and cl.get("kind") == "come" and "at" in cl)
            # two-way (check 1 v4-7): and a promise to bring to a place, that the body stood at with the goods and the
            # other never came to: owed past its hour with no due time (plans-2b's wait alone). The player's own, or one
            # its body owed before the player took it (01:31Z): missed by rule only once its hour is over
            ruled = ruled or (e.kind == "missed" and cl.get("kind") == "hand" and "place" in cl
                              and d.get("why") == "alone" and d.get("due") is None and e.tick > cl["due"])
            if ruled:
                pass
            elif (e.kind == "kept" and waits and by_rule) or (e.kind == "missed" and (own or (d.get("why") == "held") != waits)) \
                    or (e.kind == "breach" and held and fresh and not own and d["why"] != "wouldn't"):
                out.append(f"event {e.id}: {e.kind} by rule where the clause was the player's to settle")
        if e.kind == "mind_vow" and d.get("kind") == "vow":
            # vow-gate (engine 119): a reply is read for a promise to come only where it answers a line the player said
            # that asks it to come or to meet, holds nothing back, and takes no message for someone else
            rep = _e154_event(events, d.get("reply"), len(events))
            line = _vow_line(events, rep)
            if line is None or not vow_asked(line) or vow_hedged(rep.data.get("says", "")) or "tell" in rep.data:
                out.append(f"event {e.id}: a reply read for a promise to come that answers no ask to come")
        if e.kind == "mind_vow" and "unheld" in d:
            # vow-hold: a yes held as words only names a place or a time the clause wouldn't hold, says which, and no
            # promise cites it
            rep = _e154_event(events, d.get("reply"), len(events))
            fields, r3 = _plan_fields(e, rep)  # R3: as the engine held them, a slot its words don't carry dropped
            why = plan_unheld(fields, d.get("line", ""), rep.data.get("says", "") if rep is not None else "", None, None)
            if _field(e, "come") != "yes" or d["unheld"] != why or not r3 or any(
                    x.kind == "contract" and e.id in x.parents for x in events[e.id + 1:e.id + 40]):
                out.append(f"event {e.id}: a promise to come held as words only without the words' reason")
        if e.kind == "contract" and d.get("vow") is not None:
            # G2: a promise to come a villager made cites its own reply to the player's body and the reading of that
            # reply, which said yes; its one clause is a `come`, owed by it to the one it said it to, open
            cited = [events[p] for p in e.parents if type(p) is int and 0 <= p < e.id]
            rep = cited[0] if len(cited) == 2 and len(e.parents) == 2 else None
            mind = cited[1] if len(cited) == 2 and len(e.parents) == 2 else None
            if rep is None or rep.kind != "reply" or rep.id != d["vow"] or rep.actor != e.actor \
                    or rep.data.get("with") != d["with"] or mind.kind != "mind_vow" or mind.actor != e.actor \
                    or mind.data.get("reply") != rep.id or _field(mind, "come") != "yes" or d.get("proposed") != 1 \
                    or d["parties"] != [e.actor, d["with"]] or len(d["clauses"]) not in (1, 2) \
                    or (len(d["clauses"]) == 2 and not _mine_made(d, mind, events)) \
                    or {k: v for k, v in d["clauses"][0].items() if k not in ("due", "at", "place", "time")} != {
                        "by": e.actor, "to": d["with"], "kind": "come", "what": {}, "state": "open", "event": None} \
                    or ("at" not in d["clauses"][0] and not d["clauses"][0]["due"] - rep.tick >= TICKS_PER_DAY):
                out.append(f"event {e.id}: a promise to come without the villager's reply and its reading's yes")
            elif "line" in mind.data and not _plan_fields(mind, rep)[1]:
                # R3: the reading's day and time of day are held only where its two lines carry them, and its event
                # names what was dropped
                out.append(f"event {e.id}: a promise to come that holds a day or a time its words don't carry")
            elif "line" in mind.data and plan_unheld(_plan_fields(mind, rep)[0], mind.data["line"], rep.data["says"],
                                                     d["clauses"][0].get("place"), d["clauses"][0].get("time")):
                # vow-hold: words naming a place or a time of day the clause doesn't hold are words only
                out.append(f"event {e.id}: a promise to come that drops the place or time its words name")
            elif "at" in d["clauses"][0] or "place" in d["clauses"][0]:
                # plans-1: a come's place is the one its reading named, and its time the slot the reading named, a day
                # at most ahead, or, where the reading named none that holds, a walk to the place from now; it falls
                # due an hour after (R3: as the engine held the reading, a slot its words don't carry dropped)
                held = _plan_fields(mind, rep)[0]
                c, word, day = d["clauses"][0], held["time"], held["day"]
                at, days, today = c.get("at"), PLAN_DAY.get(day, 0), e.tick // TICKS_PER_DAY
                # plan-hours: the time is in the window of the reading's time of day, on the day the reading named:
                # with no day said, today or, its usual hour passed, tomorrow
                named = PLAN_TIME.get(word) is not None and days is not None and type(at) is int and c.get("time") == word \
                    and PLAN_WINDOW[word][0] <= at % TICKS_PER_DAY < PLAN_WINDOW[word][1] \
                    and at // TICKS_PER_DAY - today in ((1,) if days else (0, 1))
                if type(at) is not int or at <= e.tick or c["due"] != at + PLAN_WAIT \
                        or ("place" in c and (c["place"] != _field(mind, "where")
                                              or not plan_named(c["place"], mind.data.get("line", ""), rep.data["says"]))) \
                        or not (named or ("place" in c and "time" not in c and at - e.tick < TICKS_PER_DAY // 2)):
                    out.append(f"event {e.id}: a promise to come whose place or time its reading didn't name")
        elif e.kind == "contract" and ("twoway" in d or "confirmed" in d or any("tw" in c for c in d["clauses"])):
            # A villager's delivery needs its private yes. Player commitments in Say-Back need the typed yes.
            stakes = events[0].data["population"].get("stakes", {})
            confirm = stakes.get("talk", {}).get("sayback")
            if ("declared" in d or d.get("proposed")) and _declared_contract(events, e):
                continue
            if d.get("proposed"):
                if len(e.parents) != 3 or type(e.parents[2]) is not int or not 0 <= e.parents[2] < e.id \
                        or not _tw_decision(events, events[e.parents[2]], e):
                    out.append(f"event {e.id}: a delivery without the villager's private yes to those terms")
                continue
            if confirm or "confirmed" in d:
                if not confirm or not _tw_confirmed(events, e):
                    out.append(f"event {e.id}: say-back without a live draft and its typed yes")
                continue
            line, mind = ((_e154_event(events, e.parents[0], e.id), _e154_event(events, e.parents[1], e.id))
                          if len(e.parents) == 2 else (None, None))
            rd = (mind.data.get("read") or {}) if mind is not None else {}
            c = d["clauses"][0] if len(d["clauses"]) == 1 else {}
            goods = (*COUNTS, *stakes.get("goods", {}).get("items", ()))
            want = {} if rd.get("what") in ("visit", "meeting") else \
                {rd.get("what"): int(rd["count"])} if rd.get("what") in goods and str(rd.get("count")).isdigit() else None
            if line is None or line.kind != "said" or line.actor != e.actor or line.data.get("with") != d["with"] \
                    or mind is None or mind.kind != "mind_interpret" or mind.id != d.get("twoway") or mind.data.get("line") != line.id \
                    or mind.data.get("attempt") != INTERPRET_LINE or mind.data.get("speaker") != e.actor \
                    or (rd.get("sure"), rd.get("act"), rd.get("by")) != ("clear", "promises", "speaker") \
                    or d["parties"] != [e.actor, d["with"]] or want is None or c.get("what") != want \
                    or (c.get("by"), c.get("to"), c.get("kind"), c.get("state"), c.get("event")) \
                    != (e.actor, d["with"], "come" if want == {} else "hand", "open", None) or c.get("tw") not in TW_WINDOWS \
                    or _tw_released(events, line, e.id):
                out.append(f"event {e.id}: a promise on the player's own word without its line and its reading's promise")
            elif not _tw_r3(e, line, rd, events):
                out.append(f"event {e.id}: a promise on the player's own word that holds a slot its line doesn't carry")
        elif e.kind == "unheld":
            # two-way, step 1: a promise that held nothing cites the line and its reading, and says why
            line = _e154_event(events, e.parents[0], e.id) if len(e.parents) == 2 else None
            mind = _e154_event(events, e.parents[1], e.id) if len(e.parents) == 2 else None
            rd = (mind.data.get("read") or {}) if mind is not None else {}
            if line is None or mind is None or line.kind != "said" or line.actor != e.actor \
                    or type(d.get("line")) is not int or d["line"] != line.id \
                    or mind.kind != "mind_interpret" or type(mind.data.get("line")) is not int \
                    or mind.data["line"] != line.id \
                    or mind.data.get("listener") != d.get("to") \
                    or (d.get("why") not in TW_WHY and not (d.get("why") == _SW.TW_MIXED_WHY
                                                            and _tw_mixed(events, mind, rd))) \
                    or (d["why"] == "released") != _tw_released(events, line, e.id) \
                    or (d["why"] == "repayment" and (rd.get("sure"), rd.get("act"), rd.get("by"))
                        != ("clear", "promises", "speaker")) \
                    or (d["why"] in TW_SLOT_WHY and not _tw_r3(e, line, rd, events)) \
                    or (d["why"] not in TW_SLOT_WHY and "unsaid" in d) \
                    or (_tw_mixed(events, mind, rd) and d["why"] not in TW_MIXED_REASONS[_tw_unified(events)]):
                out.append(f"event {e.id}: unheld {d}")
        elif e.kind == "contract" and d.get("bring") is not None:
            if not _bring_made(e, events):
                out.append(f"event {e.id}: a promise to bring that its reply and its reading's fields don't hold")
        elif e.kind == "contract" and d.get("between") is not None:
            # contract-3: a promise between two villagers cites the talk and the asker's `plea` it answers, a yes,
            # and holds the plea's own terms: a lend (the food handed in the plea, the price owed by the asker at
            # the due time) or food later (owed by the one asked)
            p = events[d["between"]] if type(d.get("between")) is int and 0 <= d["between"] < e.id else None
            pd = p.data if p is not None else {}
            if p is not None and pd.get("rule") == "lend":
                want = [{"by": pd["to"], "to": p.actor, "kind": "hand", "what": {"food": 1}, "due": None,
                         "state": "done", "event": p.id},
                        {"by": p.actor, "to": pd["to"], "kind": "hand", "what": {"coin": pd["price"]}, "due": pd["due"],
                         "state": "open", "event": None}]
            else:
                want = [{"by": pd.get("to"), "to": e.actor, "kind": "hand", "what": {"food": 1}, "due": pd.get("due"),
                         "state": "open", "event": None}]
            talk_p = _e154_event(events, e.parents[0] if len(e.parents) >= 2 else None, e.id)
            if p is None or p.kind != "plea" or pd.get("yes") != 1 or p.actor != e.actor or e.parents[-1] != p.id \
                    or talk_p is None or talk_p.kind != "talk" or d["parties"] != [e.actor, pd["to"]] \
                    or d["with"] != pd["to"] or d.get("proposed") != 1 or d["clauses"] != want:
                out.append(f"event {e.id}: a promise between villagers without its plea's yes and terms")
        elif e.kind == "plea":
            # contract-3: a plea answers a talk its asker was in, to the other; a drawn answer is the roll's, and a
            # no without a draw is to one that broke its word to the one asked
            t = _e154_event(events, e.parents[0] if e.parents else None, e.id)
            drawn = "roll" in d
            if t is None or t.kind != "talk" or {e.actor, d.get("to")} != {t.actor, t.data.get("with")} \
                    or d.get("rule") not in ("lend", "later") or d.get("yes") not in (0, 1) \
                    or (drawn and d["yes"] != int(d["roll"] < d["limit"])) \
                    or (not drawn and (d["yes"] != 0 or d.get("why") != "broke word")):
                out.append(f"event {e.id}: plea {d}")
        elif e.kind == "contract" and d.get("proposed"):
            # contract-2: a promise a villager made on its own (T1) cites its answer to the player's typed line, which
            # offered that term and heard an ask for food, and its own held yes to that speaker, made before; its one
            # clause is the term, owed by it, open
            if not all(type(p) is int and 0 <= p < e.id for p in e.parents):
                out.append(f"event {e.id}: contract malformed parents {e.parents}")
                continue
            cited = [events[p] for p in e.parents]
            mind = next((c for c in cited if c.kind == "mind_answer"), None)
            dec = next((c for c in cited if c.kind in ("decided", "mind_decide")), None)
            term = ((mind.data.get("typed") or {}).get("promise") if mind is not None else None) or {}
            yes = dec is not None and (_field(dec, "answer") if dec.kind == "mind_decide" else dec.data.get("answer")) == "yes"
            want = [{"by": e.actor, "to": d["with"], "kind": "hand", "what": term.get("what"), "due": term.get("due"),
                     "state": "open", "event": None}]
            if mind is None or mind.actor != e.actor or _field(mind, "gives") != "food" or not yes \
                    or dec.actor != e.actor or dec.data.get("with") != d["with"] or dec.id >= mind.id \
                    or d["parties"] != [e.actor, d["with"]] or d["clauses"] != want:
                out.append(f"event {e.id}: a proposed contract without its term, the heard ask and the villager's yes")
        elif e.kind == "contract":
            if not all(type(p) is int and 0 <= p < e.id for p in e.parents):
                out.append(f"event {e.id}: contract malformed parents {e.parents}")
                continue
            cited = [events[p] for p in e.parents]
            deal = next((c for c in cited if c.kind == "deal"), None)
            dec = next((c for c in cited if c.kind == "decided"), None)
            if deal is None or not deal.data["ok"] or dec is None or dec.data.get("answer") != "yes" \
                    or "later" not in dec.data or e.actor != d["parties"][0]:
                out.append(f"event {e.id}: contract without its deal and the receiver's yes")
        elif e.kind in ("kept", "breach"):
            if not e.parents or not all(type(p) is int and 0 <= p < e.id for p in e.parents):
                out.append(f"event {e.id}: {e.kind} malformed parents {e.parents}")
                continue
            con = events[e.parents[0]]
            c = con.data["clauses"][d["clause"]] if con.kind == "contract" and d.get("contract") == con.id \
                and type(d.get("clause")) is int and 0 <= d["clause"] < len(con.data["clauses"]) else None
            # a clause ends once: by its own kept or breach, or (plans-2a) void, named by the breach that voided it
            mine = [x for x in events[con.id + 1:e.id] if x.kind in ("kept", "breach", "missed")
                    and x.parents and x.parents[0] == con.id and d["clause"] in (x.data["clause"], x.data.get("voids"))]
            due = ([c["due"]] + [x.data["due"] for x in mine if x.kind == "missed"])[-1] if c is not None else 0
            what = d.get("gives") if e.kind == "kept" else d.get("owed")
            early = e.kind == "breach" and (d["why"] == "wouldn't" if due is None else e.tick <= due)
            # 71: a "couldn't" says why it couldn't (Contracts._short), and nothing else does
            early = early or (e.kind == "breach" and (d["why"] == "couldn't") != (d.get("short") in SHORTS))
            if c is None or e.actor != c["by"] or d["to"] != c["to"] or what != c["what"] \
                    or any(x.kind != "missed" for x in mine) or early:
                out.append(f"event {e.id}: {e.kind} {d}")
            elif e.kind == "breach":
                expected = _voids(events, e, con)
                held_b, _ = whose[e.id]
                own_b = held_b and con.actor == e.actor and not con.data.get("proposed") and "declared" not in con.data
                met_b = c.get("mine") == 1 or (c.get("tw") is not None and c["kind"] == "come")
                if own_b and not met_b and d.get("mend"):
                    out.append(f"event {e.id}: breach sets mend on a player's own word")
                if ("voids" in d and type(d["voids"]) is not int) or d.get("voids") != expected:
                    out.append(f"event {e.id}: a breach that voids {d.get('voids')!r}, where the player's open half is "
                               f"{expected}")
            elif len(e.parents) >= 2:
                by = events[e.parents[-1]]
                if by.kind == "act" and by.data.get("action") == "offer":
                    if len(e.parents) != 2 or not _e155_handover(events, by, e) or by.tick != e.tick:
                        out.append(f"event {e.id}: kept cites an offer {by.id} that doesn't cover it")
                elif by.kind == "act" and by.data.get("action") in ("give_food", "give_coin"):  # Engine 156 (P0-2)
                    if len(e.parents) != 2 or not _e155_handover(events, by, e):
                        out.append(f"event {e.id}: kept cites a give {by.id} that doesn't cover it")
                elif by.kind == "act" and by.data.get("action") == "settle":
                    if len(e.parents) != 2 or by.origin != "player" or by.actor != e.actor or by.tick != e.tick \
                            or type(by.data.get("target")) is not int or by.data["target"] != d["to"]:
                        out.append(f"event {e.id}: kept cites an invalid settle {by.id}")
                elif by.kind in ("mind_interpret", "mind_hands"):
                    tg = typed_gift(by)
                    mv = _e155_moved(events, e)
                    ok_tg = (len(e.parents) == 2 and tg is not None and by.tick == e.tick
                             and by.data.get("with", by.data.get("speaker")) == e.actor and by.actor == d["to"]
                             and tg[0] not in by.data.get("tapped", ()) and bool(mv)
                             and (set(mv) == {tg[0]} if tg[1] == "all" else (
                                 tg[1].isdigit() and _e155_covers({tg[0]: int(tg[1])}, mv))))
                    if not ok_tg:
                        out.append(f"event {e.id}: kept cites a typed gift {by.id} that doesn't cover it")
                elif by.kind == "receipt":
                    if not (len(e.parents) == 2 and by.id in d.get("payments", ()) and not _moved(events, d)
                            and by.actor == e.actor and by.tick == e.tick
                            and by.data.get("ok") is True and by.data.get("why") == "paid"):
                        out.append(f"event {e.id}: kept cites an invalid receipt {by.id}")
                elif by.kind in ("deliver_due", "come_due", "weighed", "resolved"):
                    if len(e.parents) != 2 or by.actor != e.actor or by.id >= e.id:
                        out.append(f"event {e.id}: kept cites an invalid {by.kind} {by.id}")
                elif by.kind == "mind_turn":
                    if len(e.parents) != 2 or by.actor != e.actor or by.tick != e.tick:
                        out.append(f"event {e.id}: kept cites an invalid mind_turn {by.id}")
                elif by.kind == "declared":
                    if len(e.parents) != 2 or by.actor != e.actor or by.tick != e.tick or by.data.get("act") != "settle":
                        out.append(f"event {e.id}: kept cites an invalid declared {by.id}")
                elif by.kind == "contract":
                    if len(e.parents) != 2 or by.id != con.id:
                        out.append(f"event {e.id}: kept cites an invalid contract {by.id}")
                else:
                    out.append(f"event {e.id}: kept cites unexpected parent {by.id} ({by.kind})")
        elif e.kind == "mended":
            if not e.parents or not all(type(p) is int and 0 <= p < e.id for p in e.parents):
                out.append(f"event {e.id}: mended malformed parents {e.parents}")
                continue
            b = events[e.parents[0]]
            again = [x for x in events[b.id + 1:e.id] if x.kind == "mended" and x.parents[0] == b.id]
            if b.kind != "breach" or d.get("breach") != b.id or e.actor != b.actor or d["to"] != b.data["to"] \
                    or d["gives"] != b.data["owed"] or d["back"] != b.data["cost"] // 2 or again \
                    or (d["contract"], d["clause"]) != (b.data["contract"], b.data["clause"]):
                out.append(f"event {e.id}: mended {d}")
            elif len(e.parents) == 1 or (len(e.parents) == 2 and events[e.parents[-1]].kind == "mend_due"):  # contract-2: by rule (the
                # player's settle cites its act instead): a breach whose breaker meant to make good, from the tick
                # after it and for mend_days (Review of #145); G2: a walk's cites its `mend_due`, for this breach
                # and by its breaker (Review of #154)
                cfg = events[0].data.get("population", {}).get("stakes", {}).get("contracts") if events else None
                days = {**CONTRACT_DEFAULTS, **(cfg or {})}["mend_days"]
                walk = events[e.parents[-1]] if len(e.parents) == 2 else None
                held_m, fresh_m = whose[e.id]
                con_m = _e154_event(events, b.parents[0], b.id) if b.parents else None
                cl_m = con_m.data["clauses"][b.data["clause"]] if con_m is not None and con_m.kind == "contract" \
                    and type(b.data.get("clause")) is int and 0 <= b.data["clause"] < len(con_m.data.get("clauses", ())) \
                    else {}
                met_m = cl_m.get("mine") == 1 or (cl_m.get("tw") is not None and cl_m["kind"] == "come")
                if held_m and fresh_m and not met_m:
                    out.append(f"event {e.id}: mended by rule where the breach was the player's to settle")
                elif b.data.get("mend") != 1 or not b.tick < e.tick <= b.tick + days * TICKS_PER_DAY \
                        or (walk is not None and (walk.actor != e.actor or walk.data.get("breach") != b.id
                                                  or walk.id >= e.id)):
                    out.append(f"event {e.id}: mended by rule {d}")
            else:
                by = events[e.parents[-1]]
                if by.kind == "act" and by.data.get("action") == "offer":
                    if len(e.parents) != 2 or not _e155_handover(events, by, e) or by.tick != e.tick:
                        out.append(f"event {e.id}: mended cites an offer {by.id} that doesn't cover it")
                elif by.kind == "act" and by.data.get("action") in ("give_food", "give_coin"):  # Engine 156 (P0-2)
                    if len(e.parents) != 2 or not _e155_handover(events, by, e):
                        out.append(f"event {e.id}: mended cites a give {by.id} that doesn't cover it")
                elif by.kind == "act" and by.data.get("action") == "settle":
                    if len(e.parents) != 2 or by.origin != "player" or by.actor != e.actor or by.tick != e.tick \
                            or type(by.data.get("target")) is not int or by.data["target"] != d["to"]:
                        out.append(f"event {e.id}: mended cites an invalid settle {by.id}")
                elif by.kind in ("mind_interpret", "mind_hands"):
                    tg = typed_gift(by)
                    mv = _e155_moved(events, e)
                    ok_tg = (len(e.parents) == 2 and tg is not None and by.tick == e.tick
                             and by.data.get("with", by.data.get("speaker")) == e.actor and by.actor == d["to"]
                             and tg[0] not in by.data.get("tapped", ()) and bool(mv)
                             and (set(mv) == {tg[0]} if tg[1] == "all" else (
                                 tg[1].isdigit() and _e155_covers({tg[0]: int(tg[1])}, mv))))
                    if not ok_tg:
                        out.append(f"event {e.id}: mended cites a typed gift {by.id} that doesn't cover it")
                elif by.kind == "receipt":
                    if not (len(e.parents) == 2 and by.id in d.get("payments", ()) and not _moved(events, d)
                            and by.actor == e.actor and by.tick == e.tick
                            and by.data.get("ok") is True and by.data.get("why") == "paid"):
                        out.append(f"event {e.id}: mended cites an invalid receipt {by.id}")
                elif by.kind == "mind_turn":
                    if len(e.parents) != 2 or by.actor != e.actor or by.tick != e.tick:
                        out.append(f"event {e.id}: mended cites an invalid mind_turn {by.id}")
                elif by.kind == "declared":
                    if len(e.parents) != 2 or by.actor != e.actor or by.tick != e.tick or by.data.get("act") != "settle":
                        out.append(f"event {e.id}: mended cites an invalid declared {by.id}")
                else:
                    out.append(f"event {e.id}: mended cites unexpected parent {by.id} ({by.kind})")
    return out + _e155_handover_violations(events, start) + _engine_154_violations(events, start)


# ---------------------------------------------------------------------------------------------------------------------
# Engine 154 / 2A: the Checker's claimed scope (review of round 8: exactly what Engine 154 changes, nothing more)
#
# Chains. In a say-back world every line the player's body says to a villager under a hold (_tw_speech_hold) opens a
# chain: the line L, its reading R (the `mind_interpret` the engine files for it) and the events that cite them, each
# named by its kind and, per parent, that parent's role on the chain or "_" + its kind: "unheld(L,R)",
# "mind_answer(L,U)", "receipt(_act,L)" (_e154_chains). Roles: U the `unheld`, A the listener's answer, P its reply, PR
# a reading of that reply, H the `hands` reader's reading of the line; Q a say-back question's reply, K the say-back
# ask, Y a typed answer to it, T its one terminal.
#
# Guarantees. Every log the engine writes passes them (each table below is read off the engine's emit sites, and every
# genuine log of the say-back suites and the scripted traffic sweeps in tests/test_engine_154_promises.py passes them,
# Checker-clean every tick), and each is reported at the later of the events that conflict, whatever their order:
#  (A) A line that held nothing (an `unheld` cites it or its reading; a mixed reading included) is a closed world:
#      every event citing its line, its one reading, its one `unheld`, its one answer, that answer's one reply and that
#      reply's reading, in any parent position, is one the engine emits for such a line (E154_UNHELD), with that
#      event's exact actor, tick, parents and data where it is the line's own bookkeeping: its speech receipt, the
#      listener's halt, the `hands` reading and the private decision every heard line gets, a non-say-back ask's
#      "neither" (re-read as a line), the villagers' talk and voice passing it on, a feeling, an occasion displaced
#      (review of round 9: that bookkeeping at most once per line, a decision once per move, each in its exact data: a
#      roll is its keyed draw, a sale's price the stall's as said, from genesis before its first step; a later line,
#      whose `said` cites only its act and the price step, cites no node). Review of round 12: such a line is never
#      relayed once its `unheld` is known (TwoWay._tw_relays_unheld; Talk._answer_line refuses it, `tell_no`
#      "unheld"): in the log's order, every `tell` whose claim began at it, or that cites it, after that `unheld` is a
#      violation, and (review of round 13) every `tell` is the shape Claims._tell emits, every `told` delivers the line
#      its opening `tell` relayed, and every open relay holds its `tell`'s line (_e154_relay_violations,
#      _e154_relay_state_violations); review of round 14: a claim's chain is exact ints at every hop or fails closed
#      (_e154_origin), every claim a villager holds began where the events that handed it on say, a pass said aloud
#      names that line (_e154_voiced_line), and a `told` cites first its errand or the talk it was delivered in;
#      review of round 15: a claim marked `relay` is held by the id of a `told` to its holder from its teller (and each
#      such claim is so marked), a talk's claim is from the other of its two, a talk hands each way a tell or a claim,
#      never both, nor two tells, and its `claims` are Talk's shape (_e154_talk_claims); every rule builds what it
#      remembers from the whole prefix and reports from `start` on (a Checker's tick sees what the full scan sees), and
#      a malformed field fails closed, never raises (_e154_event); a relay opened before the line's reading landed, and
#      its delivery, are legitimate. No claim selection (_tell_claim's conversation, its named people, `asks_of`) is
#      modeled. Review of round 10: every `said` opens a chain, and an `unheld` names the player's own typed line
#      (_e154_line_ok) or is a violation of its own, its chain checked all the same (fail closed). Nothing citing them is
#      a transfer (a
#      moving receipt, a deal, a hand-over, a sale), an obligation (a contract, a tell, a vow, a bring, a decision, an
#      accepted declaration, an ask, an aim or intent set) or a second answer or reply; a `hands` reading that read no
#      gift authorizes nothing at all. A turn that answers such a line is the engine's (_engine_154_violations: an
#      answer of the `unheld` branch's kind, one reply in the engine's words with `held`, `next` off the answer).
#  (B) A say-back ask (_tw_asked: asked where the player's line was, from its reading, its question and its draft) is a
#      closed world over its line's reading, its question, the ask and its typed answers (E154_ASK): any number of
#      "neither" readings, then at most one decisive yes or no, then exactly one terminal, the confirmed contract
#      (main's _tw_confirmed) or a `sayback_closed`, whose data, actor, parents and receipt are TwoWay._tw_finish's:
#      "declined" only on a live "no", "expired" exactly from `until` on, "dropped" before it, never two, never after
#      a decisive answer it doesn't cite; the receipt agree/decline with the ok flag the terminal implies. (Review of
#      round 9:) every typed answer is the player's own line under the ask's hold, read on the say-back prompt
#      (_tw_confirmed's typed-line checks), filed while the ask stood, and one landing after it carries exactly one
#      "no ask" while the body is held; the hold's release settles the ask before it; an act settles one only where
#      the player moved on with it (never an answer chip, a line or a hail); no ask stands past `until`.
#  (C) One outcome per line, as far as Engine 154's outcomes go: a line that held nothing has no say-back ask, decision,
#      booking or deal (A's closed world); a line asked back has no `unheld`, no second ask and no booking but its
#      ask's terminal contract.
#  (D) A mixed reading (its `also` "more") is unheld at once with acts (`released` or "mixed"), and nothing that
#      descends from it decides, asks, deals, moves or books anything (MIXED_NEVER); A covers its line.
#
# Not claimed (no 154 rule models them; the pre-existing checkers do, as on main: contract_violations, deal and trade
# checks, relay_violations, Taps, wants_violations, declared_violations): the outcomes of lines that neither held
# nothing nor were asked back (deals, quotes and their acceptance, gifts and act dispatch, the legacy decide, hands and
# vow paths, delivery decisions, declared comes); what an ordinary turn's reply goes on to cause; the citers of a booked
# contract; a re-derivation of each unheld reason from world state (a "busy", a "duplicate" or an owed-good "repayment"
# is checked for what it entails, not re-decided); nearness and sleep at a say-back terminal (taken as the terminal and
# its receipt record them); and a mind's verbatim words, which are recorded, never judged. A line released before its
# reading landed holds nothing too, but its turn is an ordinary one (_tw_unheld attaches nothing to it): its answer is
# allowed and not closed. All of it is quiet with the seam off (_e154), so a log read under the no_engine_154 rollback
# gets exactly main's verdicts.
# ---------------------------------------------------------------------------------------------------------------------

# Engine 154 (review of round 8): what may cite each node of a line that held nothing (A), by label (_e154_unheld_ok
# holds each to its exact shape). L: its speech receipt, the listener's halt and private reading or decision on hearing
# it, its one reading and one `unheld`, the one answer (citing the `unheld` where the turn is told of it, the line
# alone where the line was released first), a "neither" to a non-say-back ask re-read as this line, a `tell` (review
# of round 12: none passes, _e154_relay_violations reports each), talk, voice, a feeling, an occasion displaced, a
# reconnect want's trigger (the line the last direct exchange) and the listener's walk while its listening hold runs.
# R: the `unheld`. U: the answer. A: its one reply, a refused declaration, an aim ended (done or dropped), a feeling,
# the listener's halt or walk. P: a refused declaration, its reading, a reconnect want's trigger, a day of talking
# counted (review of round 11: the reply on a new day, Living._feel_scan). PR: nothing. H (a `hands` reading of no
# gift): nothing.
E154_UNHELD = {
    "L": ("receipt(_act,L)", "halt(L)", "mind_hands(L)", "decided(L)", "mind_decide(L)", "mind_interpret(L)",
          "mind_yesno(L,_ask)", "unheld(L,R)", "mind_answer(L,U)", "mind_answer(L)", "tell(_reply,L)", "talk",
          "voiced", "life(L)", "displaced(L,_)", "trigger(_genesis,L)", "activity(L)"),
    "R": ("unheld(L,R)",),
    "U": ("mind_answer(L,U)",),
    "A": ("reply(A)", "declared(A,P)", "life(A)", "halt(A)", "activity(A)"),
    "P": ("declared(A,P)", "mind_interpret(P)", "trigger(_genesis,P)", "life(P)"),
    "PR": (),
    "H": (),
}
# What may cite each node of a say-back ask (B): the reading its question, the ask and its confirmed booking; the
# question the ask and a reconnect want's trigger (_e154_reconnect); the ask its typed answers, a halt and its one
# terminal; a typed answer the terminal that cites it and that terminal's receipt (the decisive one), its "no ask"
# receipt (one read once the ask was settled), or nothing (a "neither"); a closure its answer's receipt. A booked
# contract is cited by its own life (kept, missed, breach...): no 154 rule closes it.
E154_ASK_TERMINALS = ("contract(L,R,K,Y)", "sayback_closed(K)", "sayback_closed(K,Y)", "sayback_closed(K,_act)")
E154_ASK = {
    "R": ("reply(R)", "ask(L,R,Q)", "contract(L,R,K,Y)"),
    "Q": ("ask(L,R,Q)", "trigger(_genesis,Q)"),  # (review of round 11: a reconnect want, the question their last words)
    "K": ("mind_yesno(_said,K)", "halt(K)", *E154_ASK_TERMINALS),
    "Y": ("contract(L,R,K,Y)", "sayback_closed(K,Y)", "receipt(Y,T)", "receipt(Y)"),
    "T": ("receipt(Y,T)",),  # (a `sayback_closed`; a booked contract has a life of its own)
}
# Engine 155 (sim_twoway.SAYBACK_CHIP_OK): what an `agree` / `decline` chip settling a standing say-back ask adds,
# read through the module (_e154_ask_labels): its booking cites the reading and the ask with the chip last, and the
# chip's receipt cites the chip and the terminal (a `sayback_closed(K,_act)` is a terminal already: Player._weigh's).
E155_CHIP = {"R": ("contract(L,R,K,_act)",), "K": ("contract(L,R,K,_act)",), "T": ("receipt(_act,T)",)}


def _e154_ask_labels(role: str) -> tuple:
    """What may cite a say-back ask's node of `role` (E154_ASK), with E155_CHIP's labels where the chip seam is on."""
    return E154_ASK[role] + (E155_CHIP.get(role, ()) if _SW.SAYBACK_CHIP_OK else ())


# The private decision every heard line may get before any reading (Talk._talk_decide: a food ask, or a buy where its
# words name one), and the moves it may decide
E154_HEARD_MOVES = ("asks_food", "wants_to_buy_food")

def _e154() -> bool:
    """Whether Engine 154's checks below run: TwoWay._tw_unheld_turn, read through the module. With that seam patched
    off (153) every rule here is quiet, so an old or forged log gets exactly 153's verdicts."""
    return bool(_SW.TwoWay._tw_unheld_turn(None, {"occasion": {"unheld": "on"}}))


def _e154_relays() -> bool:
    """Engine 154 (review of round 12): whether a line that held nothing is never relayed (TwoWay._tw_relays_unheld,
    read through the module on a one-event log whose `unheld` names line 0). With that seam patched off (153), or every
    154 check (_e154), the rule below is quiet."""
    from types import SimpleNamespace
    probe = SimpleNamespace(events=[SimpleNamespace(kind="unheld", data={"line": 0})])
    return _e154() and bool(_SW.TwoWay._tw_relays_unheld(probe, {"origin": 0}))


def _e154_origin(events: list[Event], cid, holder) -> int | None:
    """The event a claim `holder` holds by id `cid` began at (its `origin`), as Claims._pass hands one on: a `told` gave
    its `to` the teller's claim (its `claim`), a `talk` gave each receiver its `claims` entry's; any other event is the
    claim's own first event (a player's `said` line, for a line). Review of round 14: every hop is held to the engine's
    shape, or the chain is malformed and this is None (fail closed, never skipped): each id and each holder an exact
    int (never a bool or a float), each hop's claim an earlier event, a `told` read by its own `to`, a `talk` by one of
    its two, its `claims` a list of [receiver, claim] pairs of exact ints with one entry for the receiver."""
    exact = lambda v: type(v) is int  # noqa: E731
    for _ in range(len(events) + 1):
        if not (exact(cid) and 0 <= cid < len(events) and exact(holder)):
            return None
        e = events[cid]
        if e.kind == "told":
            if e.data.get("to") != holder or not exact(e.data.get("to")) or not exact(e.data.get("claim")) \
                    or not e.data["claim"] < e.id:
                return None
            holder, cid = e.actor, e.data["claim"]
        elif e.kind == "talk":
            cs, pair = e.data.get("claims"), (e.actor, e.data.get("with"))
            if holder not in pair or not all(exact(i) for i in pair) or not isinstance(cs, list) or not all(
                    isinstance(c, list) and len(c) == 2 and exact(c[0]) and exact(c[1]) for c in cs):
                return None
            got = [c[1] for c in cs if c[0] == holder]
            if len(got) != 1 or not got[0] < e.id:
                return None
            holder, cid = (pair[1] if holder == pair[0] else pair[0]), got[0]
        else:
            return cid
    return None


def _e155_context_people(events: list[Event], listener: int, speaker: int, text: str, before_id: int,
                         tick: int, agents: list) -> list[set[int]]:
    """Mirror Claims._context_people purely from the event log."""
    if not (_SW.CONTEXT_RELAY and third_person(text)):
        return []
    for e in reversed(events[:before_id]):
        if tick - e.tick > OCCASION_TICKS:
            break
        if e.kind == "reply" and e.actor == listener and e.data.get("with") == speaker and not e.data.get("apart"):
            said = e.data.get("says", "")
            return [g for g in named_people(said, agents, listener)
                    if g - {listener, speaker}] if said else []
    return []


def _e155_relay_request_ok(events: list[Event], line: Event, mind: Event) -> bool:
    """Whether `line`/`mind` holds as a valid CONTEXT_RELAY message to come (not unheld 'shape')."""
    rd = (mind.data.get("read") or {}) if mind is not None else {}
    pop = events[0].data["population"]
    rl = pop.get("stakes", {}).get("relay") or {}
    if not (_SW.CONTEXT_RELAY and rl and rd.get("sure") == "clear" and rd.get("act") == "proposes"
            and rd.get("by") == "someone else" and rd.get("what") in TW_RELAY_WHAT):
        return False
    agents = pop.get("agents", [])
    text = line.data.get("text", "")
    speaker, listener = line.actor, mind.actor
    if not (isinstance(text, str) and type(speaker) is int and type(listener) is int):
        return False
    groups = named_people(text, agents, speaker)
    if not any(g - {speaker, listener} for g in groups):
        groups = _e155_context_people(events, listener, speaker, text, line.id, line.tick, agents) or groups
    return any(g - {speaker, listener} for g in groups)


def _e154_relay_violations(events: list[Event], start: int = 0) -> list[str]:
    """Engine 154 (reviews of rounds 12 and 13): a line that held nothing (an `unheld` names it, for any reason, mixed
    included) is never relayed once that is known. The engine can refuse only what is known: Talk._answer_line refuses a
    relay (`tell_no` TW_RELAY_NO) of a line an `unheld` already names (TwoWay._tw_relays_unheld), and the unheld turn
    itself takes on no `tell` at all (the closed world A). So, in the log's order:
      - a relay's opening (`tell`) is one the engine opens (Claims._tell: its claim an exact int, its parents exactly
        [its source, its claim], one tell a source) and is a violation where an `unheld` naming the line its claim began
        at (_e154_origin), or any line it cites in any parent position, came before it;
      - a delivery (`told`) fulfils the opening it cites (Claims._told: parents [the errand or talk, the `tell`], that
        tell its actor's to the same person for the same player), holds a claim (an exact int) that began at the line
        that opening's claim began at, and so is a violation where that opening is. Review of round 14: its first parent
        is what it was delivered in, the `tell_due` errand of that tell (its actor's, to the same person for the same
        player) or a `talk` of the two that tick; and a tell is delivered at most once;
      - a claim whose origin can't be resolved (_e154_origin: a malformed id or hop anywhere in its chain) fails closed;
      - (review of round 14) a pass said aloud (a `voiced` of turn "pass") names, as its `claim` and its last parent, the
        line its source (the `talk` or `told` that passed it, parents[1]) handed its listener; an answer to it (turn
        "heard") the line of the pass it answers;
      - (review of round 15) a talk's `claims` are the shape Talk's pair writes (_e154_talk_claims), and a talk hands each
        way (to each listener) a tell held for it or else one claim, never both, and never two tells; what was delivered,
        and in which talk, is built from the whole prefix (a second delivery is seen from any `start`).
    A relay opened before the line's `unheld` existed (its reading landed later) is legitimate, and so is its later
    delivery. Each is reported at the `tell` or `told`. Quiet with the seam off (_e154_relays)."""
    if not _e154_relays():
        return []
    unheld = {}
    for e in events:
        if e.kind == "unheld":
            for line in (e.data.get("line"), e.parents[0] if e.parents else None):
                if type(line) is int:
                    unheld.setdefault(line, e)

    def before(line, x: Event):
        u = unheld.get(line) if type(line) is int else None
        return u if u is not None and u.id < x.id else None

    out, sources, delivered, dirs = [], {}, {}, {}
    exact = lambda v: type(v) is int  # noqa: E731
    for x in events:
        if x.kind == "voiced" and x.id >= start and x.data.get("turn") in ("pass", "heard"):
            out += _e154_voiced_line(events, x)
        if x.kind == "talk" and x.id >= start and "claims" in x.data:
            out += _e154_talk_claims(x)
        if x.kind not in ("tell", "told"):
            continue
        d, ps = x.data, x.parents
        cid = d.get("claim")
        shaped = type(cid) is int and len(ps) == 2 and all(type(p) is int and 0 <= p < x.id for p in ps) \
            and 0 <= cid < x.id
        if x.kind == "tell":
            first = sources.setdefault(ps[0], x.id) if ps and type(ps[0]) is int else None
            if x.id < start:
                continue
            if not (shaped and ps[1] == cid and first == x.id):
                out.append(f"event {x.id}: `tell` (event {x.id}) {d} on {ps} is not a relay the engine opens: its claim"
                           " an exact id, its parents [its source, its claim], one tell a source")
            line = _e154_origin(events, cid, x.actor)
            if line is None:
                out.append(f"event {x.id}: `tell` (event {x.id}) holds claim {cid!r}, whose origin can't be resolved (a"
                           " malformed id or hop in its chain): it relays no line the engine holds")
            if (u := before(line, x)) is not None:
                out.append(f"event {x.id}: `tell` (event {x.id}) relays line {line}, a line that held nothing"
                           f" (event {u.id}): such a line is never relayed")
            hit = next(((p, u) for p in ps if not (type(line) is int and p == line) and (u := before(p, x)) is not None),
                       None)
            if hit is not None:  # (whatever its claim says: one citing such a line in any position)
                out.append(f"event {x.id}: `tell` (event {x.id}) cites line {hit[0]}, a line that held nothing (event"
                           f" {hit[1].id}): such a line is never relayed")
            src = events[ps[0]] if shaped else None
            sayback = bool((events[0].data.get("population", {}).get("stakes", {}).get("talk") or {}).get("sayback")) \
                if events and events[0].kind == "genesis" else False
            if src is not None and sayback and src.kind != "reply":
                out.append(f"event {x.id}: `tell` (event {x.id}) cites {src.kind} {src.id} without its reply")
            elif src is not None and src.kind == "mind_answer":
                out.append(f"event {x.id}: `tell` (event {x.id}) cites mind_answer {src.id} directly without its reply")
            elif src is not None and src.kind == "reply":  # (review of round 10: an answer's relay holds the line it
                ans = events[src.parents[0]] if src.parents and type(src.parents[0]) is int \
                    and 0 <= src.parents[0] < src.id else None  # answers or an earlier one, Claims._tell_claim,
                said = ans.parents[0] if ans is not None and ans.parents else None  # never a line said after it)
                if not (type(said) is int and type(line) is int and line <= said):
                    out.append(f"event {x.id}: `tell` (event {x.id}) relays line {line}, not the line its reply"
                               f" answers (event {said}) or an earlier one")
                elif type(said) is int and 0 <= said < ans.id and events[said].kind == "said" \
                        and ans.kind == "mind_answer":
                    pop = events[0].data["population"]
                    rl_cfg = pop.get("stakes", {}).get("relay") or {}
                    pop_agents = pop.get("agents", [])
                    said_ev = events[said]
                    if pop.get("stakes", {}).get("relay") is not None:
                        conv_cands, direct_cands, direct_unique = set(), set(), set()
                        cur_tick = said_ev.tick
                        for s in reversed(events[:said_ev.id + 1]):
                            if s.kind == "said" and s.actor == said_ev.actor and s.data.get("with") == x.actor:
                                if s.id != said_ev.id and s.tick + OCCASION_TICKS <= cur_tick:
                                    break
                                cur_tick = s.tick
                                stext = s.data.get("text", "")
                                if not isinstance(stext, str):
                                    continue
                                grps = named_people(stext, pop_agents, s.actor)
                                if not any(g - {x.actor, s.actor} for g in grps):
                                    grps = _e155_context_people(events, x.actor, s.actor, stext, s.id, s.tick,
                                                                pop_agents) or grps
                                cands = {i for g in grps for i in (g - {x.actor, s.actor})}
                                conv_cands.update(cands)
                                if s.id == said_ev.id:
                                    direct_cands = cands
                                    direct_unique = {next(iter(g - {x.actor, s.actor})) for g in grps
                                                     if len(g - {x.actor, s.actor}) == 1}
                        allowed = direct_cands if direct_cands else (conv_cands if rl_cfg.get("come") else None)
                        offered_tell = ans.data.get("tell")
                        if (allowed is not None and d.get("to") not in allowed) or (
                                isinstance(offered_tell, list) and d.get("to") not in offered_tell):
                            out.append(f"event {x.id}: `tell` (event {x.id}) names {d.get('to')}, whom"
                                       f" the line did not offer")
                        elif d.get("to") in direct_unique and len(direct_cands) <= 3 and line != said_ev.id:
                            out.append(f"event {x.id}: `tell` (event {x.id}) relays line {line}, not the latest"
                                       f" line ({said_ev.id}) that named or referred to {d.get('to')}")
            continue
        t = events[ps[1]] if shaped else None
        if not (t is not None and t.kind == "tell" and t.actor == x.actor and t.data.get("to") == d.get("to")
                and t.data.get("for") == d.get("for") and type(t.data.get("claim")) is int):
            if x.id < start:
                continue
            out.append(f"event {x.id}: `told` (event {x.id}) {d} on {ps} delivers no relay the engine opened")
            line = _e154_origin(events, cid, x.actor)
            if (u := before(line, x)) is not None:
                out.append(f"event {x.id}: `told` (event {x.id}) relays line {line}, a line that held nothing"
                           f" (event {u.id}): such a line is never relayed")
            continue
        # (review of round 15: what was delivered, and in which talk, is built from the whole prefix, then reported
        # only from `start` on, so a Checker's tick sees a second delivery of a relay delivered ticks before)
        first_told = delivered.setdefault(t.id, x.id)
        via = events[ps[0]]  # (review of round 14: Sim's errand end, `tell_due`, or Talk's talk pair, Claims._told)
        pair = (via.actor, via.data.get("with")) if via.kind == "talk" else ()
        in_talk = via.kind == "talk" and via.tick == x.tick and exact(d.get("to")) and exact(x.actor) \
            and all(exact(i) for i in pair) and sorted(pair) == sorted((x.actor, d["to"]))
        twice = dirs.setdefault((via.id, x.actor, d["to"]), x.id) if in_talk else None
        if x.id < start:
            continue
        if not ((via.kind == "tell_due" and via.actor == x.actor and via.parents == [t.id] and via.tick <= x.tick
                 and via.data.get("to") == d.get("to") and via.data.get("for") == d.get("for") and exact(d.get("to")))
                or in_talk):
            out.append(f"event {x.id}: `told` (event {x.id}) on {ps} cites {via.kind} (event {via.id}) first, not the"
                       f" errand of its relay (event {t.id}) or a talk of the two it was delivered in")
        if in_talk:  # (review of round 15: Talk's pair, sim_talk, hands each way one tell held for the other or else
            # one claim, never both, and never a second tell that way in the one talk)
            cs = via.data.get("claims")
            if isinstance(cs, list) and any(isinstance(c, list) and c[:1] == [d["to"]] and exact(c[0]) for c in cs):
                out.append(f"event {x.id}: `told` (event {x.id}) delivers a relay to {d['to']} in talk (event"
                           f" {via.id}), which also passes it a claim: a talk hands each way a tell or a claim, never"
                           " both")
            if twice != x.id:
                out.append(f"event {x.id}: `told` (event {x.id}) is a second delivery to {d['to']} in talk (event"
                           f" {via.id}) after event {twice}: a talk hands each way at most one tell")
        if first_told != x.id:
            out.append(f"event {x.id}: `told` (event {x.id}) delivers the relay (event {t.id}) event"
                       f" {first_told} delivered already")
        line, opened = _e154_origin(events, cid, x.actor), _e154_origin(events, t.data["claim"], t.actor)
        if line is None or opened is None:
            out.append(f"event {x.id}: `told` (event {x.id}) holds claim {cid!r} for its relay (event {t.id}), whose"
                       " origin can't be resolved (a malformed id or hop in its chain): it delivers no line the engine"
                       " holds")
        elif line != opened:
            out.append(f"event {x.id}: `told` (event {x.id}) delivers line {line}, not line {opened} its relay (event"
                       f" {t.id}) opened")
        for at in {line, opened}:
            if (u := before(at, t)) is not None:
                out.append(f"event {x.id}: `told` (event {x.id}) relays line {at}, a line that held nothing (event"
                           f" {u.id}, before its relay opened, event {t.id}): such a line is never relayed")
    return out


def _e154_talk_claims(x: Event) -> list[str]:
    """Engine 154 (review of round 15): a talk's `claims` as Talk's pair (sim_talk) writes it, present only where a
    claim passed: a non-empty list of [receiver, claim] pairs of exact ints, each receiver one of the two (never twice),
    each claim earlier than the talk and among its parents (the sources it cites). Fails closed on anything else."""
    cs, pair = x.data.get("claims"), (x.actor, x.data.get("with"))
    exact = lambda v: type(v) is int  # noqa: E731
    ok = isinstance(cs, list) and 0 < len(cs) <= 2 and all(exact(i) for i in pair) and pair[0] != pair[1] \
        and all(isinstance(c, list) and len(c) == 2 and exact(c[0]) and exact(c[1]) and c[0] in pair
                and 0 <= c[1] < x.id and c[1] in x.parents for c in cs) \
        and len({c[0] for c in cs}) == len(cs)
    return [] if ok else [f"event {x.id}: `talk` (event {x.id}) passes claims {cs!r} between {pair!r} on {x.parents}:"
                          " not the claims a talk passes (one [receiver, claim] of exact ints each way, cited)"]


def _e154_voiced_line(events: list[Event], x: Event) -> list[str]:
    """Engine 154 (review of round 14): the line a claim's words said aloud name (Voice._said_pass, _said_back: data
    `claim` the claim's origin, parents [the call, the source, that origin]). A pass's is the line its source handed its
    listener (_e154_origin from the `told` or `talk` by `to`, the one Claims._pass gave it to); an answer's, the line of
    the pass it answers. Exact ints throughout; anything else fails closed."""
    d, ps = x.data, x.parents
    cid = d.get("claim")
    src = events[ps[1]] if len(ps) == 3 and all(type(p) is int and 0 <= p < x.id for p in ps) else None
    if src is None:
        want = None
    elif d["turn"] == "pass":
        want = _e154_origin(events, src.id, d.get("to")) if src.kind in ("told", "talk") else None
    else:
        want = src.data.get("claim") if src.kind == "voiced" and src.data.get("turn") == "pass" else None
    if type(want) is int and type(cid) is int and cid == want == ps[2]:
        return []
    return [f"event {x.id}: `voiced` (event {x.id}) {d.get('turn')} names line {cid!r} on {ps}, not line {want} its"
            f" source handed on (a pass said aloud names the line it passed)"]


def _e154_relay_state_violations(sim: Sim) -> list[str]:
    """Engine 154 (review of round 13): each open relay a villager holds (Claims._tell) holds the line its `tell` event's
    claim began at (_e154_origin): the relay's recorded `origin` is the logged claim's. Review of round 15: a claim marked
    `relay` (Claims._pass from Claims._told) is held by the id of a `told` to its holder from its teller, and only such a
    claim (a claim a talk passed can never carry it, or its prompt says the player asked for it to be passed on); a claim
    a talk passed is from the other of its two. Quiet with the seam off."""
    if not _e154_relays():
        return []
    out, es = [], sim.events
    for a in sim.state["agents"]:
        for r in a.get("relays", []):
            ev = es[r["event"]] if type(r.get("event")) is int and 0 <= r["event"] < len(es) else None
            cid = ev.data.get("claim") if ev is not None and ev.kind == "tell" else None
            got = _e154_origin(es, cid, a["id"]) if type(cid) is int else None
            if not (type(got) is int and type(r.get("origin")) is int and got == r["origin"]):
                out.append(f"agent {a['id']} open tell {r}: its `tell` holds claim {cid!r}, not line {r.get('origin')}")
        for c in a.get("claims", []):  # (review of round 14: every claim held, a delivered one included, began where
            got = _e154_origin(es, c.get("id"), a["id"])  # the events that handed it on say: id -> told/talk -> origin)
            if not (type(got) is int and type(c.get("origin")) is int and got == c["origin"]):
                out.append(f"agent {a['id']} claim {c.get('id')!r} (origin {c.get('origin')!r}): the events that handed"
                           f" it on began at {got}")
            # (review of round 15) a claim delivered for a tell (Claims._told's pass, `relay` 1) is held by the id of
            # that `told`, to its holder, from its teller; and a claim held by the id of a `told` to it is that one
            ev = es[c["id"]] if type(c.get("id")) is int and 0 <= c["id"] < len(es) else None
            told = ev is not None and ev.kind == "told" and type(ev.data.get("to")) is int and ev.data["to"] == a["id"]
            if "relay" in c or told:
                if not (told and type(c.get("relay")) is int and c["relay"] == 1 and type(c.get("from")) is int
                        and c["from"] == ev.actor):
                    out.append(f"agent {a['id']} claim {c.get('id')!r} (origin {c.get('origin')!r}, relay"
                               f" {c.get('relay')!r}, from {c.get('from')!r}): a claim delivered for a tell is held by"
                               " its `told` to its holder, from its teller, and only such a claim")
            elif ev is not None and ev.kind == "talk" and not (
                    type(c.get("from")) is int and type(ev.data.get("with")) is int and c["from"] != a["id"]
                    and sorted((ev.actor, ev.data["with"])) == sorted((a["id"], c["from"]))):
                out.append(f"agent {a['id']} claim {c.get('id')!r} (from {c.get('from')!r}): a claim passed in a talk"
                           f" (event {ev.id}) is from the other of its two")
    for q in list(sim.state.get("voice", [])) + [f.get("q", {}) for f in sim.state.get("voicing", {}).values()]:
        if q.get("k") not in ("pass", "heard"):  # (a pass waiting to be said aloud, or its answer: the same line)
            continue
        ev = es[q["event"]] if type(q.get("event")) is int and 0 <= q["event"] < len(es) else None
        got = None if ev is None else _e154_origin(es, ev.id, q.get("to")) if q["k"] == "pass" else \
            ev.data.get("claim") if ev.kind == "voiced" else None
        if not (type(got) is int and type(q.get("origin")) is int and got == q["origin"]):
            out.append(f"voice entry {q}: its source (event {q.get('event')}) handed on line {got}")
    return out


def _tw_reread(events: list[Event], mind: Event):
    """Engine 154 (review of round 4): the reading the engine records for a player's line in a say-back world, from its
    `mind_interpret` event's raw output alone, as Interpret._interp_land reads it (interpret.parse: the same
    interpret_read, enums and seams, interpret.ALSO among them; {} where the call failed or the output is out of form,
    an `also` off its list included). None where the event can't be a say-back line reading at all."""
    pop, world = events[0].data["population"], events[0].data["map"]["places"]
    talk = {**TALK_DEFAULTS, **pop.get("stakes", {}).get("talk", {})}
    d, m = mind.data, mind.mind
    li, who = d.get("line"), [d.get("speaker"), d.get("listener")]
    if not talk.get("sayback") or d.get("attempt") != INTERPRET_LINE or not isinstance(m, dict) \
            or not isinstance(m.get("raw_output"), str) or type(li) is not int or not 0 <= li < mind.id \
            or events[li].kind != "said" or mind.parents != [li] \
            or not all(type(i) is int and 0 <= i < len(pop["agents"]) for i in who):
        return None
    if m.get("finish_reason") in ("error", "late", "length"):
        return {}
    deals = bool(talk["acts"] and talk["sayback"] and talk["buy"])
    a, t = (pop["agents"][i]["name"] for i in who)
    return parse(m["raw_output"], places(a, t, world), deals=deals, line=_e155_line(events, mind)) or {}


def _tw_asked(events: list[Event], ask: Event) -> bool:
    """Engine 154 (review of round 4): a say-back ask is the one TwoWay._tw_land asks: its parents exactly [the player's
    line, its reading, the engine's question], each as emitted in that line's own commit, its reading what the raw
    output reads as (_tw_reread, whatever acts is), a line that holds both halves (not _tw_mixed), and its terms the
    draft that reading makes (_tw_terms, as _tw_confirmed reads a confirmed one)."""
    if len(ask.parents) != 3 or not all(type(i) is int and 0 <= i < ask.id for i in ask.parents):
        return False
    line, mind, reply = (events[i] for i in ask.parents)
    d = ask.data
    # review of round 6: the provenance a confirmation is held to, here where it is asked, confirmed or not: the line is
    # the one the player's act typed under its hold (_tw_speech_hold: the act's text, target, tick and possess), not
    # released before the ask, and every event on the chain has the origin the engine gives it
    if not (line.origin == reply.origin == ask.origin == "rule" and mind.origin == "mind"
            and line.kind == "said" and _tw_speech_hold(events, line, ask.actor) is not None
            and events[_tw_speech_hold(events, line, ask.actor)].origin == "player"  # (round 8: the player's possess)
            and not _e154_released(events, line, ask.id)):
        return False
    if not (line.kind == "said" and mind.kind == "mind_interpret" and reply.kind == "reply"
            and line.id < mind.id < reply.id < ask.id and line.tick == mind.tick == reply.tick == ask.tick
            and mind.parents == [line.id] and mind.data.get("line") == line.id and mind.data.get("filed") == line.tick
            and mind.data.get("speaker") == line.actor == d.get("to")
            and mind.data.get("listener") == mind.actor == ask.actor == reply.actor == line.data.get("with")
            and reply.parents == [mind.id] and reply.data.get("with") == line.actor
            and reply.data.get("says") == d.get("question") and "held" not in reply.data):
        return False
    rd = _tw_reread(events, mind)
    if not rd or rd != mind.data.get("read") or _tw_mixed(events, mind, rd):
        return False
    # (review of round 6: an own promise whose words repay or reverse an ask is unheld before any draft, TwoWay._tw_land)
    if (rd.get("act"), rd.get("by")) == ("promises", "speaker") \
            and (_SW.REPAYMENT.search(line.data["text"]) or _SW.REVERSE_ASK.match(line.data["text"])):
        return False
    # review of round 5: the ask's data is exactly the one reconstruction (_tw_sayback_ask: its question, one clause or
    # two, `unsaid` and `until`, no other key), and its question reply exactly the engine's (Talk._reply of the question)
    built = _tw_sayback_ask(events, line, mind, ask.actor, ask.tick)
    if not built or d != built[1] or reply.data != {"with": line.actor, "says": built[1]["question"], "next": "carry_on"}:
        return False
    c = built[0][2][0]  # and one TwoWay._tw_land asks: a delivery by the villager is its decision, a declared come its own
    talk = {**TALK_DEFAULTS, **events[0].data["population"].get("stakes", {}).get("talk", {})}
    return not (c["by"] == ask.actor and (c["kind"] == "hand" or (talk.get("declare") and c["kind"] == "come")))


def _e154_chains(events: list[Event]) -> dict:
    """Engine 154 (review of round 7): every player line's chain in one pass, events in log order (every parent stands
    before its child): {line id: {"line", "role" (event id -> role), "cit" (node id -> [(citer, label, pattern)]),
    "nodes" (role -> [events])}}. An event that cites a node is named relative to that node's chain and becomes a node
    itself when its name is the one the engine gives that role (_e154_role); it may cite several chains (a typed yes
    cites its own line and another line's ask) and is named on each. A new line is named on the chains its own parents
    cite before it opens its own (review of round 9: the engine's `said` cites its act and the stall's price step only,
    never a chain's node, so a line hung off an earlier turn is a citer like any other). Review of round 10: every
    `said` opens one, and so does whatever an `unheld` or a say-back ask names as its line, whether or not its
    provenance validates (_e154_line_ok): a line that isn't the player's typed one is a violation of its own
    (_engine_154_violations), never a way out of its chain's checks."""
    chains, owner = {}, {}
    named = {x.parents[0] for x in events if (x.kind == "unheld" or (x.kind == "ask" and x.data.get("action") == "sayback"))
             and x.parents and type(x.parents[0]) is int and 0 <= x.parents[0] < x.id}
    for x in events:
        opens = x.kind == "said" or x.id in named
        hit = []
        for p in x.parents:
            if type(p) is int and 0 <= p < x.id and p in owner and owner[p] not in hit:
                hit.append(owner[p])
        for sid in hit:
            ch = chains[sid]
            pat = [ch["role"][p] if type(p) is int and p in ch["role"] else
                   "_" + (events[p].kind if type(p) is int and 0 <= p < len(events) else "?") for p in x.parents]
            label = f"{x.kind}({','.join(pat)})"
            for p in dict.fromkeys(x.parents):
                if type(p) is int and p in ch["role"]:
                    ch["cit"].setdefault(p, []).append((x, label, pat))
            role = None if opens else _e154_role(x, label, pat, ch["line"])
            if role is not None and x.id not in owner:
                ch["role"][x.id] = role
                owner[x.id] = sid
                ch["nodes"].setdefault(role, []).append(x)
        if opens:
            chains[x.id] = {"line": x, "role": {x.id: "L"}, "cit": {}, "nodes": {"L": [x]}}
            owner[x.id] = x.id
    return chains


def _e154_line_ok(events: list[Event], line: Event) -> bool:
    """Engine 154 (review of round 10): whether `line` is a player's line as the engine files one (Talk._say): a rule
    `said` to a villager, the exact words, target and tick of the say act the player typed under a possess of that body
    (_tw_speech_hold), the possess the player's."""
    to = line.data.get("with")
    if line.kind != "said" or line.origin != "rule" or type(to) is not int:
        return False
    hold = _tw_speech_hold(events, line, to)
    return hold is not None and events[hold].origin == "player"


def _e154_role(x: Event, label: str, pat: list, line: Event) -> str | None:
    """The role an event citing a player line's chain takes on it, by the name the engine's emit sites give it (the
    scope block above); None for an event that is no node of the chain."""
    d = x.data
    if label == "mind_interpret(L)" and d.get("attempt") == INTERPRET_LINE and d.get("line") == line.id:
        return "R"
    if x.kind == "mind_answer" and pat[:1] == ["L"]:
        return "A"
    if x.kind in ("contract", "sayback_closed") and "K" in pat:
        return "T"
    return {"unheld(L,R)": "U", "reply(R)": "Q", "reply(A)": "P", "mind_yesno(_said,K)": "Y",
            "mind_hands(L)": "H"}.get(label) or (
        "K" if label == "ask(L,R,Q)" and d.get("action") == "sayback" else
        "PR" if label == "mind_interpret(P)" and d.get("attempt") == INTERPRET_REPLY else None)


def _e154_out(m: Event):
    """A mind event's recorded reply as the engine read it when it landed (sim._parse): a JSON object, or None."""
    try:
        out = json.loads(m.mind["raw_output"])
    except (ValueError, TypeError, KeyError, RecursionError):
        return None
    return out if isinstance(out, dict) else None


def _e154_typed_read(x: Event, fixed: dict, optional=()) -> bool:
    """Engine 154 (review of round 9): a typed reading (Typed._typed_file, landed by _yesno_land or _hands_land) carries
    exactly the data the engine files for it, `fixed` plus any of `optional`, and the `read` its recorded reply reads as."""
    from .sim_typed import hands_read, yesno_read
    d = x.data
    if not isinstance(x.mind, dict) or not set(fixed) | {"read"} <= set(d) <= set(fixed) | {"read", *optional} \
            or any(d[k] != v for k, v in fixed.items()):
        return False
    out = _e154_out(x)
    return d["read"] == (yesno_read(out) if fixed["kind"] == "yesno" else hands_read(out) or {})


def _e154_heard_decision(events: list[Event], x: Event, by: int, to: int) -> bool:
    """Engine 154 (review of round 9): the private decision Talk._talk_decide files for a typed line `by` said to `to`,
    exactly as emitted: a food ask (TYPED_MOVE, no price) or the sale a line may be read as (BUY_MOVE, its price,
    `typed`); a `decided` is the keyed roll (its stream, the tick as index, the draw itself, the answer it gives under its
    limit), a `mind_decide` the call's record (`kind`, `attempt`, the act's record on the acts route), nothing more."""
    from .rng import Rng
    d = x.data
    move, facts = d.get("move"), d.get("facts")
    if not ({"with", "move", "facts"} <= set(d) and d["with"] == by and move in E154_HEARD_MOVES
            and isinstance(facts, list) and len(facts) == 2 and all(f in (0, 1) and type(f) is int for f in facts)
            and ("price" in d) == ("typed" in d) == (move == BUY_MOVE) and d.get("typed", 1) == 1
            and d.get("redo", 1) == 1 and d.get("t1", 1) == 1 and ("t1" not in d or move != BUY_MOVE)):
        return False
    if "price" in d and d["price"] != food_price_at(events, x.parents[0]):
        return False  # (the sale's price is the stall's in force as the line was said: Economy._price; review of
        # round 10: from genesis before the first step, never a default)
    if x.kind == "decided":
        if x.origin != "chance" or (set(d) - {"price", "typed", "redo", "t1"}) != {
                "with", "move", "facts", "answer", "stream", "index", "roll", "limit"}:
            return False
        key = f"{'t1' if 't1' in d else 'buy' if 'typed' in d else 'talk'}:{to}:{by}"
        n = d["stream"][len(key) + 1:] if isinstance(d["stream"], str) and d["stream"].startswith(key + ":") else None
        return (d["stream"] == key or (n is not None and n.isdigit() and n[0] != "0")) and d["index"] == x.tick \
            and type(d["limit"]) is int and d["roll"] == Rng(events[0].data["seed"]).at(d["stream"], x.tick, 0, 999) \
            and d["answer"] == ("yes" if d["roll"] < d["limit"] else "no")
    acts = "act" in d
    return x.origin == "mind" and "t1" not in d and d.get("kind") == "decide" \
        and (d.get("attempt") in LINE_ATTEMPTS if acts else d.get("attempt") == DECIDE_ATTEMPT) \
        and set(d) - {"price", "typed", "redo", "think", "act"} == {"kind", "attempt", "with", "move", "facts"}


def _e154_reconnect(x: Event, node: Event, by: int, to: int) -> bool:
    """Engine 154 (review of round 11): a reconnect want's trigger (Living._want, _reconnect) citing `node`, a direct
    exchange between `by` and `to` (the line, or a reply with words that didn't part them, as _feel_scan keeps it in
    `reconnectable`): either of the two, of the other, a day or more on, its drive fixed by genesis. The rest of what it
    holds (pressure, the keyed pick, once a day, once per exchange) is wants_violations' (_reconnect_ok)."""
    d = x.data
    return x.kind == "trigger" and x.origin == "rule" and x.parents == [0, node.id] and d.get("kind") == "reconnect" \
        and d.get("when") == "want" and d.get("cites") == node.id and x.actor in (by, to) and by != to \
        and d.get("who") == (to if x.actor == by else by) and x.tick - node.tick >= TICKS_PER_DAY \
        and (node.kind == "said" or (node.kind == "reply" and bool(node.data.get("says"))
                                     and not node.data.get("apart")))


def _e154_walk(x: Event, node: Event, to: int) -> bool:
    """Engine 154 (review of round 11): the listener's walk under a hold whose event is `node` (the listening stay a
    line sets, Talk._listen, or the stay or leave its answer sets, Talk._answer_line): an `activity` of the listener's,
    at the node's tick or any later one while the hold runs (a later line to it refreshes the stay, keeping its event),
    as Sim._act (_set_activity) or _walk_on emits it. A walk moves nothing and books nothing."""
    return x.kind == "activity" and x.actor == to and x.parents == [node.id] and x.tick >= node.tick \
        and x.origin == "rule" and {"activity", "place", "arrive"} <= set(x.data) \
        <= {"activity", "place", "arrive", "from", "idle"}


def _e154_known(x: Event, node: Event, by: int, to: int) -> bool:
    """Engine 154 (review of round 11): a day of talking Living._feel_scan counts at `node`'s tick's end, for each of
    the two who spoke (`by` and `to`), about the other: familiarity up one, why the node's kind."""
    return x.kind == "life" and x.origin == "rule" and x.parents == [node.id] and x.tick == node.tick \
        and node.kind in FEEL_TALK and x.actor in (by, to) and by != to \
        and x.data == {"feel": "known", "who": to if x.actor == by else by, "by": 1, "why": node.kind}


def _e154_event(events: list[Event], i, before: int) -> Event | None:
    """Engine 154 (review of round 15): the event a parent or a field names, read as the engine writes one (an exact
    int, an earlier event), else None, so a rule reading a malformed log fails closed rather than raising."""
    return events[i] if type(i) is int and 0 <= i < before else None


def _e154_bring(rd) -> bool:
    """sim_twoway.tw_unheld_bring (read through the module) on a reading's data, False where it isn't a reading's shape
    (a dict whose `read` is a dict): Engine 154 (review of round 15) reads a malformed reading as no request, and the
    reading itself fails (_tw_reread)."""
    return isinstance(rd, dict) and isinstance(rd.get("read") or {}, dict) and bool(_SW.tw_unheld_bring(rd))


def _e154_why(d: dict):
    """An `unheld` event's reason where it is one the engine can give a reason as (a str), else None: Engine 154 (review
    of round 15) words the reply for an unknown reason, and the `unheld` itself fails (TW_WHY)."""
    why = d.get("why")
    return why if isinstance(why, str) else None


def _e154_released(events: list[Event], line: Event, upto: int) -> bool:
    """main's _tw_released, for a line whose first parent is the act it was said under (an exact int, earlier); a line
    citing anything else reads as released (Engine 154, review of round 15: the hold can't be shown to stand, so
    nothing it would make live is)."""
    if line.parents and _e154_event(events, line.parents[0], line.id) is None:
        return True
    return _tw_released(events, line, upto)


def _e154_held(events: list[Event], body, upto: int) -> bool:
    """Whether a player held `body` just before event `upto`: its last possess or release before it is a possess."""
    for x in reversed(events[:upto]):
        if x.actor == body and x.kind in ("possess", "release"):
            return x.kind == "possess"
    return False


def _e154_unheld_ok(events: list[Event], ch: dict, role: str, x: Event, label: str, pat: list, attached: bool) -> bool:
    """Engine 154 (review of round 8): whether `x`, citing the node of role `role` on the chain `ch` of a line that held
    nothing (A), is one of the events the engine emits there (E154_UNHELD), with that event's exact actor, tick,
    parents and data where the engine fixes them. `attached`: the listener was told (its answer cites the `unheld`)."""
    line, d = ch["line"], x.data
    sid, by, to = line.id, line.actor, line.data.get("with")
    nodes = ch["nodes"]
    heard = x.actor == to and x.parents == [sid] and x.tick == line.tick and d.get("with") == by
    if role == "L":
        if label == "receipt(_act,L)":  # Talk._say's speech receipt
            return x.actor == by and x.parents == [*line.parents[:1], sid] and x.tick == line.tick \
                and x.origin == "rule" and d == {"action": "say", "ok": True, "why": "said", "to": to}
        if label == "halt(L)":  # the listener, walking, stops for the line
            return x.actor == to and x.parents == [sid] and x.tick == line.tick
        if label == "mind_hands(L)":  # Typed._typed_file's `hands` reading of the line (one, counted by the caller)
            return heard and x.origin == "mind" and _e154_typed_read(x, {"kind": "hands", "attempt": HANDS_ATTEMPT,
                                                                          "with": by}, ("tapped",))
        if label in ("decided(L)", "mind_decide(L)"):  # Talk._talk_decide: the private decision on hearing it
            return heard and _e154_heard_decision(events, x, by, to)
        if label == "mind_interpret(L)":  # its one reading (counted by the caller), filed as the line landed
            acts = bool({**TALK_DEFAULTS, **events[0].data["population"].get("stakes", {}).get("talk", {})}["acts"])
            return x.id in ch["role"] and ch["role"][x.id] == "R" and x.actor == to and d.get("speaker") == by \
                and x.origin == "mind" and x.parents == [sid] and d.get("filed") == line.tick == x.tick \
                and d.get("listener") == to and d.get("kind") == "interpret" and ("act" in d) == acts \
                and set(d) - {"act", "tapped"} == {"kind", "attempt", "line", "speaker", "listener", "filed", "read"}
        if label == "mind_yesno(L,_ask)":  # a "neither" to a standing non-say-back ask, re-read as a line
            ask = events[x.parents[1]]
            return x.actor == to == ask.actor and d.get("read") == "neither" and x.parents == [sid, ask.id] \
                and ask.kind == "ask" and ask.data.get("action") != "sayback" and x.tick == line.tick \
                and x.origin == "mind" and _e154_typed_read(x, {"kind": "yesno", "attempt": YESNO_ATTEMPT, "with": by,
                                                                "ask": ask.id})
        if label == "unheld(L,R)":  # TwoWay._tw_unheld (one, counted by the caller)
            r = events[x.parents[1]]
            return ch["role"].get(r.id) == "R" and x.actor == by and d.get("to") == to and d.get("line") == sid \
                and x.tick == r.tick and x.origin == "rule" and d.get("why") in (*TW_WHY, _SW.TW_MIXED_WHY) \
                and set(d) - {"to", "why", "line"} <= {"unsaid"}
        if label == "mind_answer(L,U)":
            return attached and x.actor == to
        if label == "mind_answer(L)":
            return not attached and x.actor == to
        if x.kind == "tell":  # reviews of rounds 12, 13: _e154_relay_violations holds every `tell` to the shape the
            if _e154_relays():  # engine opens and fails one citing the line (any position) or relaying it once its
                return True  # `unheld` is known; one opened before that is legitimate. With that seam off (153),
            # another turn's reply's relay of the line as an earlier claim
            rep = events[x.parents[0]] if len(x.parents) == 2 and pat[1] == "L" and pat[0] == "_reply" else None
            return rep is not None and x.actor == rep.actor and d.get("claim") == sid and x.origin == "rule"
        if x.kind == "talk":  # two villagers' talk passing what they hold on (sources, any position)
            return x.origin == "chance" and "R" not in pat
        if x.kind == "voiced":  # a villager voicing a claim the line made
            return x.origin == "rule" and sid in (d.get("claim"), d.get("plea")) and "R" not in pat
        if label == "life(L)":  # a feeling the line stirred (Living._feel)
            return set(d) == {"feel", "who", "by", "why"} and x.actor in (by, to)
        if x.kind == "displaced":  # the occasion it opened, displaced by the next one
            return pat[:1] == ["L"] and len(pat) == 2 and pat[1].startswith("_") and x.actor == to
        if label == "trigger(_genesis,L)":  # a reconnect want, the line their last direct exchange
            return _e154_reconnect(x, line, by, to)
        if label == "activity(L)":  # the listening hold's (Talk._listen: the line its event, each later line to the
            return _e154_walk(x, line, to)  # listener refreshing it) walk of the body while it runs (Sim._act)
        return False
    if role == "R":
        return label == "unheld(L,R)" and _e154_unheld_ok(events, ch, "L", x, label, pat, attached)
    if role == "U":
        return label == "mind_answer(L,U)" and attached and x.actor == to
    a = (nodes.get("A") or [None])[0]
    if role == "A":
        if label == "reply(A)":  # its one reply (counted, and held to the engine's words, by the caller)
            return x.actor == to
        if label == "halt(A)":  # Talk._answer_line's stay: a walker stands where it stopped
            return x.actor == to and x.parents == [a.id] and x.tick == a.tick
        if label == "activity(A)":  # its stay or leave (the answer the hold's event), walking the body while it runs:
            p = (nodes.get("P") or [None])[0]  # at once (_walk_on) or later (Sim._act; review of round 11)
            return _e154_walk(x, a, to) and p is not None and p.data.get("next") in ("stay", "leave")
        if label == "life(A)":  # an aim held ended (TwoWay._tw_unheld_aim), or a feeling; never one set
            return x.actor == to and (set(d) == {"feel", "who", "by", "why"} or (
                set(d) == {"aim_end"} and isinstance(d["aim_end"], dict)
                and d["aim_end"].get("why") in ("done", "dropped")))
    if role in ("A", "P") and label == "declared(A,P)":  # Talk._declare_land: refused, its menu being empty
        p = events[x.parents[1]]
        return x.actor == to and x.parents == [a.id, p.id] and "refused" in d and d.get("by") == to \
            and d.get("to") == by and d.get("line") == sid and ch["role"].get(p.id) == "P"
    if role == "P":
        p = _e154_event(events, x.parents[-1] if x.parents else None, x.id)  # (review of round 15: fails closed)
        if p is None:
            return False
        if label == "mind_interpret(P)":  # the reply read as a reply (Interpret._interp_reply): a record
            return d.get("attempt") == INTERPRET_REPLY and x.parents == [p.id]
        if label == "trigger(_genesis,P)":  # a reconnect want (Living), which books nothing
            return _e154_reconnect(x, p, by, to)
        if label == "life(P)":  # the reply on a new day: a day of talking for each of the two (Living._feel_scan)
            return _e154_known(x, p, by, to)
    return False


def _e154_closed(events: list[Event], start: int, talk: dict, chains: dict, turns: dict) -> list[str]:
    """Engine 154 (review of round 8): the closed worlds (A) and (B) and the one outcome (C) of the scope block above,
    over each player line's chain. Each violation is reported at the later of its event and the outcome it conflicts
    with (the line's `unheld`, or its ask), whatever order they stand in. `turns` gets each unheld turn's {"U", "A",
    "P", "PR"} by its line, for the checks of what those events carry (_engine_154_violations)."""
    out = {}

    def bad(x: Event, why: str, beside: Event | None = None):  # at the event, and at the later of the two
        for at in dict.fromkeys((x.id, max(x.id, beside.id) if beside is not None else x.id)):
            if at >= start:
                out.setdefault(at, []).append(f"event {at}: {why}")

    def over(items: list, what: str, beside: Event | None = None):  # every one past the first
        for x in items[1:]:
            bad(x, f"a second {what} (event {items[0].id} came first)", beside)

    for sid, ch in chains.items():
        line, nodes, cit = ch["line"], ch["nodes"], ch["cit"]
        reads = nodes.get("R", [])
        near = [(x, lb, p) for n in (line, *reads) for x, lb, p in cit.get(n.id, ())]
        held = sorted({x.id: x for x, _, _ in near if x.kind == "unheld"}.values(), key=lambda x: x.id)
        asks = nodes.get("K", [])
        if held:  # (A) a line that held nothing: its closed world
            u = held[0]
            rd = reads[0].data if reads else {}
            attached = _e154_bring(rd) or (u.data.get("why") != "released" and _SW.tw_attaches(talk, rd))
            over(reads, f"reading of line {sid}, a line that held nothing", u)
            over(held, f"`unheld` for line {sid}")
            answers = [x for x in nodes.get("A", [])]
            over(answers, f"answer to line {sid}, a line that held nothing", u)
            turn = {"U": held[:1], "A": answers if attached else [], "P": [], "PR": []}
            for a in turn["A"]:
                turn["P"] += [x for x, lb, _ in cit.get(a.id, ()) if lb == "reply(A)"]
            for p in turn["P"]:
                turn["PR"] += [x for x, lb, _ in cit.get(p.id, ()) if lb == "mind_interpret(P)"]
            hands = [h for h in nodes.get("H", []) if _hands_gift(h) is None]  # (a gift's settlement: Taps, 153)
            check = [("L", [line]), ("R", reads), ("U", held[:1]), ("A", turn["A"]), ("P", turn["P"]),
                     ("PR", turn["PR"]), ("H", hands)]
            flagged = set()  # one report per citer, naming the deepest node it may not cite (a reply before its line)
            for role, ns in reversed(check):
                for n in ns:
                    for x, lb, pat in cit.get(n.id, ()):
                        if x.id not in flagged and not _e154_unheld_ok(events, ch, role, x, lb, pat, attached):
                            flagged.add(x.id)
                            bad(x, f"`{lb}` (event {x.id}) cites a turn that held nothing (line {sid}, its {n.kind}"
                                   f" event {n.id}): no shape the engine emits there", u)
            # review of round 9: the line's own bookkeeping, at most what the engine emits for one line: one speech
            # receipt, one halt, one typed reading (`hands`, or a "neither" re-read as a line), one private decision
            # per move it may decide (Talk._say: the food ask, and the sale its words may be read as)
            books = {}
            for x, lb, _ in cit.get(sid, ()):
                key = {"receipt(_act,L)": "speech receipt", "halt(L)": "halt", "mind_hands(L)": "typed reading",
                       "mind_yesno(L,_ask)": "typed reading"}.get(lb)
                if lb in ("decided(L)", "mind_decide(L)"):
                    key = f"private decision on {x.data.get('move')}"
                if key is not None:
                    books.setdefault(key, []).append(x)
            for key, xs in books.items():
                over(xs, f"{key} for line {sid}, a line that held nothing", u)
            for a in turn["A"]:
                rs = [x for x, lb, _ in cit.get(a.id, ()) if lb == "reply(A)"]
                if not rs:
                    bad(a, f"an answer to line {sid}, a line that held nothing, without its reply")
                over(rs, f"reply to the answer {a.id}", u)
            for p in turn["P"]:
                over([x for x, lb, _ in cit.get(p.id, ()) if lb == "mind_interpret(P)"],
                     f"reading of the reply to line {sid}", u)
            if attached:
                turns[sid] = turn
            if asks:  # (C) never asked back as well
                for k in asks:
                    bad(k, f"line {sid} both held nothing (event {u.id}) and has a say-back ask (event {k.id}):"
                           f" a second outcome", u)
            continue
        if not asks:
            for r in reads:  # a say-back question (TwoWay._tw_reply cites the reading) only ever asks
                for x, lb, _ in cit.get(r.id, ()):
                    if lb == "reply(R)":
                        bad(x, f"a say-back question (event {x.id}) for line {sid} with no say-back ask")
            continue
        # (B) a line asked back: its closed world, and (C) one ask and its terminal only
        k = asks[0]
        over(asks, f"say-back ask for line {sid}")
        over(reads, f"reading of line {sid}, a line asked back", k)
        ids = [q.id for q in asks]
        for x, lb, _ in cit.get(sid, ()):  # (review of round 9: a later line cites its act, never the line asked back)
            if x.kind == "said":
                bad(x, f"`{lb}` (event {x.id}) hangs a line off the line asked back {sid}: no shape the engine emits",
                    k)
        for x, lb, _ in near:  # (an answer to the ask cites the ask, never the line it asks about)
            if (x.kind == "ask" and x.id != k.id) or (x.kind == "contract" and lb != "contract(L,R,K,Y)"
                                                      and lb not in _e154_ask_labels("R")) \
                    or x.kind == "sayback_closed" or (x.kind == "mind_yesno" and x.data.get("ask") in ids):
                bad(x, f"`{lb}` (event {x.id}) beside the say-back ask for line {sid} (event {k.id}): a second"
                       f" outcome", k)
        for role in ("R", "Q", "K", "Y", "T"):
            for n in nodes.get(role, []) if role != "T" else [x for x in nodes.get("T", []) if x.kind != "contract"]:
                for x, lb, _ in cit.get(n.id, ()):
                    if (lb not in _e154_ask_labels(role) and not (role == "K" and x.kind == "sayback_closed")) or (
                            lb == "trigger(_genesis,Q)"
                            and not _e154_reconnect(x, n, line.actor, line.data.get("with"))):
                        what = dict(R="reading", Q="question", K="ask", Y="answer", T="closure")[role]
                        bad(x, f"`{lb}` (event {x.id}) cites the say-back ask's {what} for line {sid} (event {n.id}):"
                               f" no shape the engine emits there", k)
        for q in nodes.get("Q", []):
            over([x for x, lb, _ in cit.get(q.id, ()) if lb == "ask(L,R,Q)"], f"ask for the say-back question {q.id}")
        over([x for r in reads for x, lb, _ in cit.get(r.id, ()) if lb == "reply(R)"],
             f"say-back question for line {sid}", k)
        for ask in asks:
            for v in _e154_ask_settled(events, ask, cit, nodes):
                bad(*v)
    return [m for i in sorted(out) for m in dict.fromkeys(out[i])]


def _hands_gift(h: Event):
    """The gift a `hands` reading read (sim_typed.hands_gives on its recorded reading), else None."""
    from .sim_typed import hands_gives
    rd = h.data.get("read")  # (review of round 15: a reading of the shape sim_typed.hands_read returns, else no gift)
    ok = isinstance(rd, dict) and all(isinstance(rd.get(k), str) for k in ("act", "owed", "hands", "count"))
    return hands_gives(rd) if ok else None


def _e155_awake_together(events: list[Event], upto: int, a_id: int, b_id: int) -> bool:
    """Engine 155: whether both agents are awake at the same place (or within REACH via Bodies) just before `upto`."""
    if not events or events[0].kind != "genesis":
        return False
    pop = events[0].data["population"]
    wmap = events[0].data.get("map")
    homes = {i: pop["families"][pop["agents"][i]["family"]]["home"] for i in (a_id, b_id)}
    asleep, where = {a_id: True, b_id: True}, dict(homes)
    held, cur_tick, f = None, 0, 0
    routes, at, working, sources_list, src = {}, {}, set(), [], {}
    for e in events[1:upto]:
        if e.tick != cur_tick:
            cur_tick, f = e.tick, 0
        d, a = e.data, e.actor
        if e.kind == "possess":
            held = d.get("agent")
        elif e.kind == "release":
            held = None
        elif e.kind == "act" and e.origin == "player":
            f = d.get("f", 0)
        elif e.kind == "sources":
            sources_list = d.get("sources", [])
        if a not in homes:
            continue
        if e.kind == "wake":
            asleep[a] = False
            where[a] = d.get("place", where[a])
            routes.pop(a, None)
        elif e.kind == "sleep":
            asleep[a] = True
            where[a] = homes[a]
            routes.pop(a, None)
        elif e.kind == "activity":
            (working.add if d.get("activity") == "work" else working.discard)(a)
            r = routes.get(a)
            if d.get("place") != (r["to"] if r else where.get(a)):
                at.pop(a, None)
            if d.get("arrive", e.tick) == e.tick:
                where[a] = d["place"]
                routes.pop(a, None)
            else:
                where[a] = None
                if "from" in d:
                    routes[a] = {"from": d["from"], "to": d["place"], "depart": e.tick}
        elif e.kind == "halt":
            routes[a] = {"from": d["pos"], "to": d["place"], "depart": d["depart"]}
        elif e.kind == "arrive":
            where[a] = d["place"]
            routes.pop(a, None)
        elif e.kind == "moved":
            where[a] = d["place"]
            routes.pop(a, None)
            at[a] = list(d["pos"])
        elif e.kind == "took_up":
            src[a] = d.get("source")
        elif e.kind == "left":
            src.pop(a, None)
    if upto < len(events) and events[upto].tick != cur_tick:
        cur_tick, f = events[upto].tick, 0
    if asleep[a_id] or asleep[b_id]:
        return False
    if where[a_id] is not None and where[b_id] is not None:
        return where[a_id] == where[b_id]
    if not wmap or held not in (a_id, b_id):
        return False
    goods_cfg = pop.get("stakes", {}).get("goods") or {}
    kinds = (goods_cfg.get("work") or {}).get("sources", {})
    side = bool(goods_cfg.get("side") and goods_cfg.get("work"))

    def _tile(aid: int):
        if aid in routes:
            r = routes[aid]
            return tile_at(r, wmap["places"][r["to"]]["anchor"], (cur_tick - 1) * SUB + f, SUB)
        if aid in at:
            return at[aid]
        if where[aid] is not None:
            return slot(own_tiles(wmap, where[aid]), aid)
        return None

    def _stands(aid: int) -> list[list[int]]:
        t0 = _tile(aid)
        if t0 is None:
            return []
        tiles = [t0]
        if aid != held and aid in working and aid not in routes and aid not in at and sources_list:
            role = pop["agents"][aid]["role"]
            kind_a = next((k for k, row in sorted(kinds.items()) if row["job"] == role), None)
            for sr in sources_list:
                place_s = place_at(wmap, sr["at"])
                if place_s is None or place_s != where.get(aid):
                    continue
                if (sr["id"] == src.get(aid)) if side else (sr["kind"] == kind_a):
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        beside = [sr["at"][0] + dx, sr["at"][1] + dy]
                        spot = beside if place_at(wmap, beside) == place_s else list(sr["at"])
                        if spot not in tiles:
                            tiles.append(spot)
        return tiles

    sa, sb = _stands(a_id), _stands(b_id)
    return bool(sa and sb and all(near(xa, xb, REACH) for xa in sa for xb in sb))


def _e154_ask_settled(events: list[Event], k: Event, cit: dict, nodes: dict) -> list[tuple]:
    """Engine 154 (review of round 8): a say-back ask `k`'s typed answers and its terminal, as Typed._yesno_land,
    Talk._settle_ask and TwoWay._tw_finish settle them (B): any number of "neither" readings (none settles anything),
    at most one decisive yes or no while it stands, which the one terminal then cites; a terminal citing no answer is
    "expired" from `until` on and "dropped" before it, never "declined"; one citing a decisive answer is the confirmed
    contract on a live yes, "declined" on a live no, else "expired" or "dropped", with the one receipt that verdict
    implies; an answer read after the terminal is refused "no ask" (exactly one, while the player holds the body). Live:
    read in time, a clean call, the hold the line was said under not released (nearness and sleep as the terminal
    records them). Review of round 9: every typed answer is held to _tw_confirmed's typed-line checks; the hold's
    release settles a standing ask before its `release` (Talk._release); a closure citing an act cites one the player
    moved on with under that hold (Player._weigh). Returns (event, why, beside)."""
    out, d = [], k.data
    until, to = d.get("until"), d.get("to")
    ys = sorted((x for x, lb, _ in cit.get(k.id, ()) if lb == "mind_yesno(_said,K)"), key=lambda x: x.id)
    ts = sorted({x.id: x for x, lb, p in cit.get(k.id, ()) if x.kind in ("contract", "sayback_closed")}.values(),
                key=lambda x: x.id)
    for t in ts[1:]:
        out.append((t, f"a second outcome for the say-back ask {k.id} (event {ts[0].id} came first)", None))
    t = ts[0] if ts else None
    line = events[k.parents[0]]
    hold = _tw_speech_hold(events, line, k.actor)
    pop = events[0].data["population"]["agents"]
    names = [pop[i]["name"] if type(i) is int and 0 <= i < len(pop) else None for i in (to, k.actor)]
    for y in ys:
        said = events[y.parents[0]]
        # review of round 9: every typed answer, decisive or not, is held to what _tw_confirmed holds a confirming yes
        # to: the player's own typed line under the hold the asked line was said under, read by the listener's mind on
        # the say-back prompt (Typed._typed_file: its exact data and parents), as its recorded reply reads
        if not (y.actor == k.actor and y.data.get("with") == to and said.kind == "said" and said.origin == "rule"
                and said.actor == to and said.data.get("with") == k.actor and y.tick == said.tick > k.tick
                and y.parents == [said.id, k.id] and y.origin == "mind"
                and _e154_typed_read(y, {"kind": "yesno", "attempt": YESNO_ATTEMPT, "with": to, "ask": k.id})
                and hold is not None and _tw_speech_hold(events, said, k.actor) == hold
                and y.mind.get("prompt_hash") == prompt_hash(sayback_prompt(
                    names[0], names[1], d.get("question"), said.data["text"]))):
            out.append((y, f"a typed answer to the say-back ask {k.id} that isn't its player's line read", None))
        if t is not None and said.id > t.id:  # (Typed._typed_file files a line against the asks standing)
            out.append((y, f"a typed answer filed against the say-back ask {k.id} after it was settled (event {t.id})",
                        None))
    # review of round 9: the hold's release settles every ask standing (Talk._release, before its `release`), so none
    # stands past it, and Sim.step settles one at `until` at the latest
    rel = next((x for x in events[k.id + 1:] if x.kind == "release" and hold is not None
                and x.parents[:1] == [hold]), None)
    if rel is not None and (t is None or t.id > rel.id):
        out.append((rel if t is None else t, f"the say-back ask {k.id} still standing at its hold's release"
                                             f" (event {rel.id})", None))
    if t is not None and type(until) is int and t.tick > until:
        out.append((t, f"an outcome for the say-back ask {k.id} past its window (until {until})", None))
    before = [y for y in ys if t is None or y.id < t.id]
    decisive = [y for y in before if y.data.get("read") in ("yes", "no")]
    chip = _e155_chip(events, t)  # Engine 155: the agree / decline chip the terminal cites, settling it
    if chip is not None and not (chip.origin == "player" and chip.actor == to and chip.tick == t.tick
                                 and k.id < chip.id and hold is not None and chip.parents == [hold]
                                 and type(chip.data.get("target")) is int and chip.data.get("target") == k.actor):
        out.append((t, f"an outcome for the say-back ask {k.id} citing a chip (event {chip.id}) that isn't its"
                       f" player's answer to it under its hold", None))
    if _SW.SAYBACK_CHIP_OK and hold is not None:
        end_id = t.id if t is not None else len(events)
        if rel is not None and rel.id < end_id:
            end_id = rel.id
        chips = [x for x in events[k.id + 1:end_id]
                 if x.kind == "act" and x.origin == "player" and x.actor == to
                 and x.data.get("action") in ("agree", "decline")
                 and type(x.data.get("target")) is int and x.data["target"] == k.actor
                 and x.parents == [hold]]
        if chips and (t is None or chip is None or chip.id != chips[0].id):
            out.append((chips[0], f"a player answer chip (event {chips[0].id}) while say-back ask {k.id} stood"
                                  f" did not settle it", t))
        for ch in chips:
            for r in events[ch.id + 1:]:
                if r.kind == "receipt" and ch.id in r.parents and r.data.get("why") == "answer in words":
                    out.append((r, f"a player answer chip (event {ch.id}) refused \"answer in words\" while"
                                   f" say-back ask {k.id} stood", t))
    for y in decisive if chip is not None else decisive[:-1] + [y for y in decisive[-1:] if y is not before[-1]]:
        out.append((y, f"a decisive answer to the say-back ask {k.id} that settled nothing", t))
    if t is None:
        for y in decisive[-1:]:
            out.append((y, f"a decisive answer to the say-back ask {k.id} with no outcome", None))
        late = next((x for x in events[k.id + 1:] if type(until) is int and x.tick > until), None)
        if late is not None:  # Sim.step settles every ask from `until` on, so none stands past it
            out.append((late, f"the say-back ask {k.id} still standing after its window (until {until})", None))
    else:
        yt = _e154_event(events, t.parents[1], t.id) if len(t.parents) == 2 else None
        yt = yt if yt is not None and yt.kind == "mind_yesno" else None
        if t.kind == "contract" and len(t.parents) == 4:  # (review of round 15: an id the engine writes, or none)
            yt = _e154_event(events, t.parents[3], t.id)
        want = decisive[-1] if decisive and decisive[-1] is before[-1] else None
        if chip is not None:
            yt = want = chip
        if (yt.id if yt is not None else None) != (want.id if want is not None else None):
            out.append((t, f"an outcome for the say-back ask {k.id} that doesn't cite its decisive answer"
                           f" ({want.id if want is not None else 'none'})", None))
        said_yes = yt is not None and (yt.data.get("action") == "agree" if yt is chip else yt.data.get("read") == "yes")
        said_no = yt is not None and (yt.data.get("action") == "decline" if yt is chip else yt.data.get("read") == "no")
        live = yt is not None and (yt is chip or (bool(yt.mind) and yt.mind.get("finish_reason") not in (
            "error", "late", "length"))) and type(until) is int and t.tick < until \
            and not _e154_released(events, line, t.id)
        timed = "expired" if type(until) is int and t.tick >= until else "dropped"
        if t.kind == "contract":
            ok = yt is not None and said_yes and live and t.parents == [*k.parents[:2], k.id, yt.id]
            if not ok:
                out.append((t, f"a booking for the say-back ask {k.id} without a live typed yes", None))
            verdict = "booked"
        else:
            verdict = t.data.get("why")
            src = _e154_event(events, t.parents[1], t.id) if len(t.parents) == 2 else None
            fine = t.actor == k.actor and t.origin == "rule" and t.tick >= k.tick and set(t.data) == {"why"} \
                and t.parents[:1] == [k.id] and len(t.parents) <= 2 and type(until) is int \
                and (len(t.parents) < 2 or src is not None)  # (review of round 15: a second parent the engine wrote)
            if src is not None and src is not yt:  # review of round 9: an act the player moved on with (Player._weigh),
                # under the ask's hold, while it stood: never an answer chip (refused "answer in words"), a line or a hail
                from .verbs import ANSWER_ACTS, HAIL_ACTS
                fine = fine and src.kind == "act" and src.origin == "player" and src.actor == to and src.tick == t.tick \
                    and k.id < src.id and hold is not None and src.parents[:1] == [hold] \
                    and src.data.get("action") not in (*ANSWER_ACTS, *SAY_ACTS, *HAIL_ACTS)
            # "declined" only on a live no; else by the clock (a live answer the two were apart or asleep for too)
            fine = fine and (verdict == timed or (verdict == "declined" and yt is not None and said_no and live))
            if verdict == "dropped" and yt is not None and live and _e155_awake_together(events, t.id, to, k.actor):
                fine = False
            if not fine:
                out.append((t, f"a `sayback_closed` {t.data} for the say-back ask {k.id} that isn't how it was settled",
                            None))
        if yt is not None:
            yes, ok = said_yes, verdict in ("booked", "declined")
            want_r = {"action": "agree" if yes else "decline", "ok": ok,
                      "why": ("said yes" if yes else "said no") if ok else "no ask", "to": k.actor}
            if yt is chip:
                rs = [x for x in events[chip.id + 1:] if x.kind == "receipt" and chip.id in x.parents]
            else:
                rs = [x for x, lb, _ in cit.get(yt.id, ()) if x.kind == "receipt"]
            if [(x.actor, x.parents, x.data) for x in rs] != [(to, [yt.id, t.id], want_r)]:
                out.append((rs[-1] if rs else t, f"the say-back answer {yt.id}'s receipt isn't the one its outcome"
                                                 f" implies: {want_r}", t))
        for y in ys:
            if y.id < t.id and y is not yt and cit.get(y.id):  # a "neither" (or a superseded answer) settles nothing
                x = cit[y.id][-1][0]
                out.append((x, f"`{cit[y.id][-1][1]}` cites the say-back answer {y.id}, which settled nothing", t))
            if y.id > t.id:  # read once the ask was settled: refused "no ask" if decisive, else nothing
                rs = [x for x, lb, _ in cit.get(y.id, ())]
                dec = y.data.get("read") in ("yes", "no")
                want_r = {"action": "agree" if y.data.get("read") == "yes" else "decline", "ok": False,
                          "why": "no ask"}
                # (review of round 9: exactly one while the player still holds the body, Typed._yesno_land; none once
                # it doesn't, as nobody is left to answer for)
                n = 1 if dec and _e154_held(events, to, y.id) else 0
                if any(x.kind != "receipt" or x.parents != [y.id] or x.data != want_r or x.actor != to
                       or x.tick != y.tick for x in rs) or len(rs) != n:
                    out.append((rs[-1] if rs else y, f"what cites the say-back answer {y.id}, read after its ask was"
                                                     f" settled, isn't its one \"no ask\"", None))
    return out


def _e155_chip(events: list[Event], t: Event | None) -> Event | None:
    """Engine 155 (sim_twoway.SAYBACK_CHIP_OK, read through the module): the `agree` / `decline` act a say-back ask's
    terminal `t` cites as its answer (TwoWay._tw_finish: a booking's last parent, a closure's second), else None. With
    the seam off, None: such a closure is Player._weigh's (an act moved on with), held to never being an answer chip."""
    if t is None or not _SW.SAYBACK_CHIP_OK:
        return None
    i = t.parents[3] if t.kind == "contract" and len(t.parents) == 4 else \
        t.parents[1] if t.kind == "sayback_closed" and len(t.parents) == 2 else None
    x = _e154_event(events, i, t.id)
    return x if x is not None and x.kind == "act" and x.data.get("action") in ("agree", "decline") else None


def _e155_says(said, names: list) -> str:
    """Engine 155 (sim_twoway.UNHELD_USE_MIND_SAYS): a mind's `says` as Talk._reply cleans it before it is said: its
    whitespace collapsed, an engine id said aloud ("#3") made the name (`names`, the population's: agents are all made
    at genesis), clipped to SAY_MAX at a sentence or word end. "" for none (no words, or not a string)."""
    if not isinstance(said, str):
        return ""
    said = ID_REF.sub(lambda m: names[int(m.group(1))] if int(m.group(1)) < len(names) else "someone",
                      " ".join(said.split()))
    return clip_reply(" ".join(said.split()))


def _e155_owes_good(events: list[Event], upto: int, by: int, to: int, good: str) -> bool:
    """Engine 155: whether `by` has any open or unmended broken clause owing `good` to `to` before `upto`."""
    debts = Debts()
    for e in events[:upto]:
        debts.see(e)
    return (any(x["by"] == by and x["to"] == to and x["left"].get(good, 0) > 0 for x in debts.open.values())
            or any(x["by"] == by and x["to"] == to and x["left"].get(good, 0) > 0 for x in debts.broken.values()))


def _e155_settle_what(events: list[Event], upto: int, by: int, to: int) -> dict | None:
    """Engine 155: mirror Contracts._settle_what(by, to) from the log before `upto` across all goods."""
    debts = Debts()
    for e in events[:upto]:
        debts.see(e)
    due = sorted((x["due"], k[0], k[1]) for k, x in debts.open.items() if x["by"] == by and x["to"] == to)
    if due:
        x = debts.open[due[0][1:]]
    else:  # (Engine 158: nor broken work, which is made good by working it)
        bids = [b for b, y in debts.broken.items() if y["by"] == by and y["to"] == to and not y["mine"]
                and not y.get("work")]
        x = debts.broken[max(bids)] if bids else None
    return None if x is None else ({k: n for k, n in x["left"].items() if n} or None)


def _e155_dup_clause(events: list[Event], upto: int, o_id: int, w_id: int, clauses: list[dict]) -> bool:
    """Engine 155: whether any open clause between `o_id` and `w_id` before `upto` matches `clauses`."""
    keys = ("by", "kind", "what", "place", "due", "tw")
    pair, live = {o_id, w_id}, {}
    for e in events[:upto]:
        d = e.data
        if e.kind == "contract" and set(d.get("parties", ())) == pair:
            for i, c in enumerate(d.get("clauses", ())):
                if c.get("state") == "open":
                    live[(e.id, i)] = dict(c)
        elif e.kind == "missed" and (d.get("contract"), d.get("clause")) in live and d.get("due") is not None:
            live[(d["contract"], d["clause"])]["due"] = d["due"]
            if type(d.get("pay_due")) is int:  # Engine 158 (F-B): the coin dated after a work clause moves with it
                for (cid, _), c in live.items():
                    if cid == d["contract"] and c.get("after") == d["clause"]:
                        c["due"] = d["pay_due"]
        elif e.kind == "kept":
            live.pop((d.get("contract"), d.get("clause")), None)
        elif e.kind == "breach":
            live.pop((d.get("contract"), d.get("clause")), None)
            if type(d.get("voids")) is int:
                live.pop((d.get("contract"), d["voids"]), None)
            if type(d.get("pay_void")) is int:  # Engine 158 (F-B): and void the coin promised after broken work
                live.pop((d.get("contract"), d["pay_void"]), None)
    return any(all(c.get(k) == new.get(k) for k in keys) for c in live.values() for new in clauses)


def _e156_sides(act, said, gives) -> tuple | None:
    """Engine 156 (P0-3b): the dialogue deal sides an interpreted act stands for: deal_sides' for a deal act; and, where
    sim_interpret.QUESTION_GIFTS is on, a clear `gives`-now reading of a line put as a question
    (sim_interpret.put_as_question) stands for its gift with nothing wanted back: its count as read, or for "all" what
    the speaker held (any count of one or more)."""
    sides = deal_sides(act)
    if sides is not None or not _SIN.QUESTION_GIFTS or said is None or said.kind != "said" \
            or not _SIN.put_as_question(said.data.get("text")) or not isinstance(act, dict) \
            or act.get("act") != "gives" or act.get("when") != "now" or act.get("by") != "speaker" \
            or act.get("sure") != "clear" or not isinstance(gives, dict) or list(gives) != [act.get("what")]:
        return sides
    n, count = gives[act["what"]], act.get("count")
    if type(n) is not int or n < 1 or not (count == "all" or (isinstance(count, str) and count.isdigit()
                                                               and int(count) == n)):
        return sides
    return dict(gives), {}


def _e156_player_give(events: list[Event], e: Event) -> bool:
    """Engine 156 (P0-2): whether give receipt `e` is the player's own give (Talk._gives_settle): its cause the player's
    chip (an `act` of the player's) or the reading of its typed words (a `mind_interpret`)."""
    src = _e154_event(events, e.parents[0] if e.parents else None, e.id)
    return src is not None and ((src.kind == "act" and src.origin == "player") or src.kind == "mind_interpret")


def _e156_owes(debts, by: int, to: int, good: str) -> bool:
    """Engine 156 (P0-3b): whether what `settle` would hand `to` from `by` as the log stands (Debts.settle's pick, for
    any good: Contracts._settle_what) holds some `good`."""
    due = sorted((x["due"], k[0], k[1]) for k, x in debts.open.items() if x["by"] == by and x["to"] == to)
    if due:
        x = debts.open[due[0][1:]]
    else:
        bids = [b for b, y in debts.broken.items() if y["by"] == by and y["to"] == to and not y["mine"]]
        x = debts.broken[max(bids)] if bids else None
    return x is not None and x["left"].get(good, 0) > 0


def _e156_question_gift_read(events: list[Event], e: Event) -> tuple | None:
    """Engine 156 (P0-3b): where `e` moved a gift at once (a give receipt why "gave", or a deal of an offer that wants
    nothing and cites only its source) on a `gives` reading of a line put as a question: (giver, receiver, good)."""
    d = e.data
    if e.kind == "receipt" and d.get("action") in PAID_GOOD and d.get("ok") and d.get("why") == "gave":
        good = PAID_GOOD[d["action"]]
    elif e.kind == "deal" and d.get("move") == "offer" and d.get("ok") and d.get("gets") == {} and len(e.parents) == 1 \
            and isinstance(d.get("gives"), dict) and len(d["gives"]) == 1:
        good = next(iter(d["gives"]))
    else:
        return None
    m = _e154_event(events, e.parents[0] if e.parents else None, e.id)
    line = _e154_event(events, m.parents[0] if m is not None and m.kind == "mind_interpret" and m.parents else None,
                       m.id if m is not None else 0)
    if line is None or line.kind != "said" or typed_gift(m) is None or typed_gift(m)[0] != good \
            or not _SIN.put_as_question(line.data.get("text")):
        return None
    return e.actor, d.get("to"), good


def _e156_good_price(events: list[Event], upto: int, good: str) -> int | None:
    """Engine 156 (P0-1): the price of a unit of `good` in force for event `upto` (Economy._good_price): the last
    `good_price` step for it before then, else its posted price (genesis' goods stake). None in a world without it."""
    step = next((p for p in reversed(events[:upto]) if p.kind == "good_price" and p.data.get("good") == good), None)
    if step is not None:
        return step.data.get("price")
    row = ((events[0].data["population"].get("stakes", {}).get("goods") or {}).get("items") or {}).get(good)
    return row.get("price") if row else None


def _e156_unheld_line(events: list[Event], m: Event, u: Event, upto: int) -> str:
    """Engine 156 (P0-1): the engine's line for the answer `m` to the line that held nothing `u`, said as reply `upto`
    (TwoWay._tw_unheld_line): for a request or a mixed line, the one good its reading names that the answering
    villager's trade makes (genesis' roles and goods), at its price in force then; else tw_unheld_say's line."""
    pop = events[0].data["population"]
    goods = (pop.get("stakes", {}).get("goods") or {}).get("items") or {}
    r = _e154_event(events, u.parents[1], u.id) if len(u.parents) == 2 else None
    rd = r.data if r is not None else {}
    why = "bring" if _e154_bring(rd) else _e154_why(u.data)
    role = pop["agents"][m.actor]["role"] if type(m.actor) is int and 0 <= m.actor < len(pop["agents"]) else None
    made = [g for g, row in goods.items() if row.get("maker") == role]
    good = _SW.unheld_sells(rd.get("read") if isinstance(rd, dict) else None, made) if goods else None
    return _SW.tw_unheld_line(why, good, _e156_good_price(events, upto, good) if good is not None else None)


def _engine_154_violations(events: list[Event], start: int = 0) -> list[str]:
    """Engine 154 (reviews of rounds 1 to 8). The closed worlds (A) and (B) and the one outcome (C) over every player
    line's chain (_e154_closed, the scope block above), then what their guarded events carry: an unheld turn's answer is
    its listener's, of the kind the `unheld` branch makes (UNHELD_ANSWER_DATA: never an offer, deal, typed gift or
    declaration), and its one reply is exactly the engine's line for what the villager was told
    (sim_twoway.tw_unheld_say: "bring" for a delivery request, else the reason) with `held` "unheld" and the `next` the
    engine reads off the answer, taking nothing on (no `tell`, `tell_no`, `answer` or `gives`); `held` on any other
    reply is a violation. Nothing descends from a mixed reading that decides, asks, deals, moves or books anything
    (MIXED_NEVER), and with acts each is unheld at once. A "duplicate" follows a contract between the same two. In a
    say-back world every line reading is what its raw output reads as (_tw_reread), acts or not; a say-back ask is
    exactly the one asked (_tw_asked), stands exactly sayback_until(its clause's due, its tick), and none is asked from
    a mixed reading. All quiet with the seam off (_e154)."""
    if not _e154() or not events:
        return []
    talk = {**TALK_DEFAULTS, **events[0].data["population"].get("stakes", {}).get("talk", {})}
    names = [x["name"] for x in events[0].data["population"]["agents"]]
    out = []

    def engine_reply(m, u, upto):
        """The reply data the engine writes for the answer `m` to the line that held nothing `u`, but `apart`: never an
        `answer` or `gives` (the branch that answers such a turn offers neither), never a relay. `upto`: the reply's id
        (Engine 156: the price its line may name is the one in force for it)."""
        try:
            o = json.loads(m.mind["raw_output"])
        except (ValueError, TypeError, KeyError, RecursionError):
            o = None
        o = o if isinstance(o, dict) else {}
        r = _e154_event(events, u.parents[1], u.id) if len(u.parents) == 2 else None
        rd = r.data if r is not None else {}
        nxt = o["next"] if o.get("next") in NEXT else "carry_on"
        failed = (m.mind or {}).get("finish_reason") in ("error", "late", "length")
        why = "bring" if _e154_bring(rd) else _e154_why(u.data)
        own = _e155_says(o.get("says"), names) if (_SW.UNHELD_USE_MIND_SAYS and not failed) else ""
        if not _SW.UNHELD_HONEST:
            if own:  # Engine 155: the villager's own words where it said any, with no `held`
                return {"with": u.actor, "says": own, "next": nxt}, False
            return {"with": u.actor, "says": _SW.tw_unheld_say(why), "next": nxt, "held": "unheld"}, True
        # Engine 156 (P0-1): `held` on every such reply; own words that accept are the engine's line, with `guard`; that
        # line names the one good of a request or a mixed line the listener makes, at its price then (_e156_good_price)
        if own and not _L.accepts(own):
            return {"with": u.actor, "says": own, "next": nxt, "held": "unheld"}, False
        line = _e156_unheld_line(events, m, u, upto)
        return {"with": u.actor, "says": line, "next": nxt, "held": "unheld", **({"guard": "accept"} if own else {})}, True

    turns = {}
    out += _e154_relay_violations(events, start)  # (review of round 12: in every world, say-back or not)
    if talk.get("sayback"):
        out += _e154_closed(events, start, talk, _e154_chains(events), turns)
        # review of round 10: an `unheld` (and a say-back ask, _tw_asked) names the player's own typed line: one whose
        # provenance doesn't validate is a violation of its own, and its chain is checked all the same (_e154_chains)
        for e in events[start:]:
            if e.kind == "unheld":
                p = e.parents[0] if e.parents and type(e.parents[0]) is int and 0 <= e.parents[0] < e.id else None
                if p is None or not _e154_line_ok(events, events[p]) or events[p].actor != e.actor \
                        or events[p].data.get("with") != e.data.get("to") or e.data.get("line") != p:
                    out.append(f"event {e.id}: an `unheld` for a line (event {p}) that isn't the one the player typed"
                               f" to its listener under its hold")
    held = set()
    for sid, turn in turns.items():
        u = turn["U"][0]
        for m in turn["A"]:
            d = m.data
            if m.id >= start and (d.get("kind") != "answer" or set(d) - set(UNHELD_ANSWER_DATA)
                                  or m.actor != u.data.get("to")):
                out.append(f"event {m.id}: an answer to a line that held nothing (event {u.id}) that carries what no"
                           f" such answer is offered: {sorted(set(d) - set(UNHELD_ANSWER_DATA))}")
            for r in turn["P"]:
                if r.parents != [m.id]:
                    continue
                want, engine = engine_reply(m, u, r.id)
                if "held" in want:  # (Engine 155: a reply in the villager's own words carries no `held`; 156: it does)
                    held.add(r.id)
                if r.id >= start and ({k: v for k, v in r.data.items() if k != "apart"} != want
                                      or r.data.get("apart", True) is not True or r.actor != m.actor):
                    words = "the engine's words" if engine else "its own words"
                    out.append(f"event {r.id}: a reply to a line that held nothing (event {u.id}) not said in"
                               f" {words} {want['says']!r}{' with `held`' if 'held' in want else ''}, to its speaker,"
                               f" taking nothing on: {r.data.get('says')!r}")
    for e in events[start:]:
        if e.kind == "reply" and "held" in e.data and e.id not in held:
            out.append(f"event {e.id}: a reply said in the engine's words that answers no line that held nothing")

    # review of round 5: the readings that also say more (a mixed line, _tw_mixed) and everything that descends from
    # them. With acts, each is unheld at once ("released" or "mixed", the one `unheld` citing [its line, it]); nothing
    # descending from it, however far, is a decision, ask, sale, trade, gift, transfer, contract or relay (MIXED_NEVER)
    mixed, taint = [], {}
    if talk.get("sayback"):
        mixed = [x.id for x in events if x.kind == "mind_interpret" and x.data.get("attempt") == INTERPRET_LINE
                 and _SW.tw_mixed(x.data.get("read"))]
        taint = {i: i for i in mixed}
        for x in events[mixed[0] + 1:] if mixed else ():
            src = next((taint[p] for p in x.parents if type(p) is int and p in taint), None)
            ex = events[x.parents[1]] if src is not None and x.kind == "trigger" and len(x.parents) == 2 \
                and type(x.parents[1]) is int and 0 <= x.parents[1] < x.id else None
            if ex is not None and ex.kind in ("said", "reply") \
                    and _e154_reconnect(x, ex, ex.actor, ex.data.get("with")):
                continue  # (review of round 11: a reconnect want's drive is genesis's; the exchange it cites is only
                # when the two last spoke, and the turn it wakes is the villager's own)
            if src is not None:
                taint[x.id] = src
                if x.kind in MIXED_NEVER and x.id >= start:
                    out.append(f"event {x.id}: `{x.kind}` from a line whose reading (event {src}) also said something"
                               f" more")
    if _tw_unified(events) and talk.get("twoway") \
            and events[0].data["population"].get("stakes", {}).get("contracts") is not None:
        for i in mixed:
            if i < start:
                continue
            m, j = events[i], i + 1
            held_for = []
            while j < len(events) and events[j].tick == m.tick:
                x, j = events[j], j + 1
                if x.kind == "unheld" and x.parents == [m.data.get("line"), i]:
                    held_for.append(x.data.get("why"))
            if held_for not in (["released"], [_SW.TW_MIXED_WHY]):
                out.append(f"event {i}: a reading that also said something more, not unheld at once: {held_for}")

    # Engine 155 (finding 4): deleted `mind_answer` / deleted `unheld` never escapes in sayback worlds.
    if talk.get("sayback"):
        for e in events[start:]:
            if e.kind == "reply":
                ps = e.parents
                src = _e154_event(events, ps[0], e.id) if len(ps) == 1 else None
                if src is None or src.actor != e.actor or src.kind not in ("mind_answer", "mind_interpret") \
                        or (src.kind == "mind_answer" and (not src.parents or _e154_event(events, src.parents[0], src.id) is None)):
                    out.append(f"event {e.id}: a reply ({e.parents}) without its answer or reading")
    if talk.get("sayback") and talk.get("twoway") \
            and events[0].data["population"].get("stakes", {}).get("contracts") is not None:
        unified = _tw_unified(events)
        interps = [m for m in events[start:] if m.kind == "mind_interpret" and m.data.get("attempt") == INTERPRET_LINE]
        if not unified and start > 0:
            seen_m = {m.id for m in interps}
            for r in events[start:]:
                if r.kind == "reply" and not r.data.get("apart") and len(r.parents) == 1 \
                        and type(r.parents[0]) is int and 0 <= r.parents[0] < r.id:
                    a_ev = events[r.parents[0]]
                    if a_ev.kind == "mind_answer" and a_ev.parents and type(a_ev.parents[0]) is int \
                            and 0 <= a_ev.parents[0] < a_ev.id:
                        line_id = a_ev.parents[0]
                        for m in events[line_id + 1:start]:
                            if m.kind == "mind_interpret" and m.data.get("attempt") == INTERPRET_LINE \
                                    and m.data.get("line") == line_id and m.actor == r.actor and m.id not in seen_m:
                                interps.append(m)
                                seen_m.add(m.id)
        if interps:
            pop = events[0].data["population"]
            counts = set(COUNTS) | set((pop.get("stakes", {}).get("goods") or {}).get("items", ()))
            c_cfg = {**CONTRACT_DEFAULTS, **(pop.get("stakes", {}).get("contracts") or {})}
            min_lo = min((m.data.get("line") if type(m.data.get("line")) is int and 0 <= m.data.get("line") < m.id else m.id)
                         for m in interps)
            unheld_by_pair = {(x.parents[0], x.parents[1]): x for x in events[min_lo:]
                              if x.kind == "unheld" and len(x.parents) == 2
                              and type(x.parents[0]) is int and type(x.parents[1]) is int}
            non_apart_replies = set()
            for r in events[min_lo:]:
                if r.kind == "reply" and not r.data.get("apart") and len(r.parents) == 1 \
                        and type(r.parents[0]) is int and 0 <= r.parents[0] < r.id:
                    a_ev = events[r.parents[0]]
                    if a_ev.kind == "mind_answer" and a_ev.parents and type(a_ev.parents[0]) is int \
                            and 0 <= a_ev.parents[0] < a_ev.id:
                        non_apart_replies.add((a_ev.parents[0], a_ev.actor))
            for m in interps:
                line = _e154_event(events, m.data.get("line"), m.id)
                if line is None or line.kind != "said" or m.parents != [line.id] or m.actor != line.data.get("with") \
                        or not _e154_line_ok(events, line):
                    continue
                rd = m.data.get("read") or {}
                text = line.data.get("text", "")
                must = False
                if unified:
                    if _tw_mixed(events, m, rd):
                        must = True
                    elif is_price_inquiry(rd, text):
                        must = False
                    elif rd.get("sure") == "clear" and rd.get("act") in ("asks", "gives", *DEAL_ACTS):
                        act = m.data.get("act") or {}
                        if rd["act"] == "gives":
                            what = rd.get("what", "")
                            if what not in m.data.get("tapped", ()) and is_trade_payment(rd, text, owes_what=False):
                                if is_trade_payment(rd, text, owes_what=_e155_owes_good(
                                        events, m.id, line.actor, m.actor, what)):
                                    must = True
                            if not must:
                                gift = typed_gift(m)
                                if gift and talk.get("hands"):
                                    if gift[0] not in m.data.get("tapped", ()) and gift[0] not in ("food", "coin") \
                                            and gift[0] not in counts:
                                        must = True
                                else:
                                    must = True
                        elif rd["act"] in DEAL_ACTS:
                            is_buy_food = (act.get("act") == "offers_buy" and act.get("by") == "listener"
                                           and act.get("what") == "food" and act.get("count") == "1"
                                           and act.get("back") == "coin" and act.get("when") == "now")
                            if not is_buy_food:
                                sides = deal_sides(act) if act.get("act") in DEAL_ACTS else None
                                if sides is None or not (set(sides[0]) <= counts and set(sides[1]) <= counts):
                                    must = True
                        else:  # rd["act"] == "asks"
                            sale = bool(talk.get("buy") and buy_words(text))
                            if act.get("act") == "offers_buy":
                                is_buy_food = (act.get("by") == "listener" and act.get("what") == "food"
                                               and act.get("count") == "1" and act.get("back") == "coin"
                                               and act.get("when") == "now")
                                if not is_buy_food:
                                    sides = deal_sides(act)
                                    if sides is None or not (set(sides[0]) <= counts and set(sides[1]) <= counts):
                                        must = True
                            else:
                                expected = from_move("asks_food")
                                if talk.get("declare") and not sale:
                                    n = act.get("count", "")
                                    if isinstance(n, str) and n.isdigit() and 1 <= int(n) <= min(3, c_cfg["max_food"]):
                                        expected = {**expected, "count": n}
                                if act != expected:
                                    owed = _e155_settle_what(events, m.id, m.actor, line.actor) if (
                                        talk.get("declare") and act.get("act") == "asks"
                                        and act.get("by") == "listener" and act.get("when") == "now") else None
                                    if not (owed and act.get("what") in owed
                                            and all((_inv_at(None, events, 0, m.id, m.actor, k) or 0) >= v
                                                    for k, v in owed.items())):
                                        must = True
                    elif not rd or (rd.get("sure") == "unsure" and rd.get("act") in (
                            "promises", "proposes", "asks", "gives", *DEAL_ACTS)):
                        must = True
                    elif rd.get("sure") == "clear" and rd.get("act") in ("promises", "proposes"):
                        if not _e155_relay_request_ok(events, line, m):
                            own = (rd.get("act"), rd.get("by")) == ("promises", "speaker")
                            if own and (_SW.REPAYMENT.search(text) or _SW.REVERSE_ASK.match(text)):
                                must = True
                            else:
                                terms = _tw_terms(events, line, m, m.actor, unified=True,
                                                  allow_sleep=bool(talk.get("declare")))
                                if terms is None:
                                    must = True
                                elif terms[2] is not None and (
                                        _e155_dup_clause(events, m.id, line.actor, m.actor, terms[2])
                                        or (own and rd.get("what") in TW_GOODS
                                            and _e155_owes_good(events, m.id, line.actor, m.actor, rd["what"]))):
                                    must = True
                else:
                    had_hands_gift = any(x.kind == "mind_hands" and x.parents == [line.id] and _hands_gift(x) is not None
                                         for x in events[line.id + 1:m.id + 1])
                    has_open_ask = any(a.kind == "ask" and a.actor == m.actor and a.data.get("to") == line.actor
                                       and not any(t.id < m.id and a.id in t.parents for t in events[a.id + 1:m.id]
                                                   if t.kind in ("contract", "sayback_closed", "receipt", "deal"))
                                       for a in events[:m.id])
                    if not had_hands_gift and not has_open_ask and (line.id, m.actor) in non_apart_replies:
                        if not rd or (rd.get("sure") == "unsure" and rd.get("act") in ("promises", "proposes")):
                            must = True
                        elif rd.get("sure") == "clear" and rd.get("act") in ("promises", "proposes") and (
                                _tw_mixed(events, m, rd) or (
                                    not _e155_relay_request_ok(events, line, m) and (
                                        ((rd.get("act"), rd.get("by")) == ("promises", "speaker")
                                         and (_SW.REPAYMENT.search(text) or _SW.REVERSE_ASK.match(text)))
                                        or _tw_terms(events, line, m, m.actor, unified=False,
                                                     allow_sleep=bool(talk.get("declare"))) is None))):
                            must = True
                if must and (line.id, m.id) not in unheld_by_pair:
                    out.append(f"event {m.id}: a reading of line {line.id} that could not hold without its `unheld`")

    for e in events[start:]:
        d = e.data
        if e.kind == "unheld" and d.get("why") == "duplicate":
            # the same clause already stood between the two, so a contract between them came before (necessary only:
            # a reason the engine can't have given is refused, where re-drafting the clause can't be done exactly)
            two = (e.actor, d.get("to"))
            if not any(x.kind == "contract" and x.data.get("parties") in ([*two], [*two[::-1]]) for x in events[:e.id]):
                out.append(f"event {e.id}: a duplicate with nothing booked between the two before it")
        elif e.kind == "mind_interpret" and d.get("attempt") == INTERPRET_LINE and talk.get("sayback"):
            re_rd = _tw_reread(events, e)
            if re_rd is None or not isinstance(d.get("read"), dict) or d.get("read") != re_rd:
                out.append(f"event {e.id}: a line reading that isn't what its raw output reads as")
        elif e.kind == "ask" and d.get("action") == "sayback":
            c = d.get("clause") or (d.get("clauses") or [{}])[0]
            window = isinstance(c, dict) and type(c.get("due")) is int \
                and d.get("until") == _SW.sayback_until(c["due"], e.tick)
            if not window:
                out.append(f"event {e.id}: a say-back ask that doesn't stand exactly its window")
            mind = events[e.parents[1]] if len(e.parents) > 1 and type(e.parents[1]) is int \
                and 0 <= e.parents[1] < e.id else None
            if mind is not None and mind.kind == "mind_interpret" and _tw_mixed(events, mind, mind.data.get("read") or {}):
                out.append(f"event {e.id}: a say-back ask from a line that also asked or promised something more")
            elif window and not _tw_asked(events, e):  # (a wrong window is its one fault: `until` is in the data)
                out.append(f"event {e.id}: a say-back ask that isn't the one its line, reading and question ask")
    return out


PAID_GOOD = {"give_food": "food", "give_coin": "coin"}  # part B: the good a give hands over


def _moved(events: list[Event], d: dict) -> dict:
    """part B: what a `kept` or `mended` handed over itself: what it names (`gives`), less what the gives it names
    (`payments`) paid toward it; a count paid in full is left out."""
    left = dict(d["gives"])
    for r in d.get("payments", ()):
        x = events[r].data
        left[PAID_GOOD[x["action"]]] = left.get(PAID_GOOD[x["action"]], 0) - x["pays"]
    return {k: v for k, v in left.items() if v}


class Debts:
    """part B (Steering 2026-12-11 15:35Z), followed from the log: each clause of goods while it is open (`open`, by
    (contract, clause): its by, to, due as the last `missed` moved it, and what it still owes) or broken and not
    made good (`broken`, by breach), what still owes being its terms less the gives paid toward it (receipts with
    `toward`, `paid`). An open clause on the player's own word (two-way's `tw`) is followed too, though no give pays
    it while open: `settle` alone hands it over, whereas once broken it is paid as any broken debt of goods; and a
    broken promise to come (`come`, owing nothing; the player's half of a meeting `mine`), which settle may make good
    (player symmetry: Debts.settle mirrors settle's pick). Engine 158 (F-B): a promise of work (`work`, owing nothing)
    is followed as an open clause, and the coin promised after it (PC-5, the pay clause's `after`) moves with its
    `missed` (`pay_due`) and is void with its breach (`pay_void`): no give pays toward it then."""

    def __init__(self):
        self.n, self.open, self.broken, self.paid, self.come = 0, {}, {}, {}, {}
        self.after = {}  # Engine 158 (F-B): (contract, work clause) -> the pay clause dated after it

    def see(self, e: Event):
        d, self.n = e.data, e.id + 1
        if e.kind == "contract":
            for i, c in enumerate(d["clauses"]):
                if type(c.get("after")) is int:
                    self.after[(e.id, c["after"])] = i
                if c["state"] == "open" and c["kind"] == "come":  # (only its breach is followed)
                    self.come[(e.id, i)] = {"by": c["by"], "to": c["to"], "due": c["due"], "at": "at" in c,
                                            "tw": "tw" in c, "mine": bool(c.get("mine")), "left": {}}
                elif c["state"] == "open":
                    self.open[(e.id, i)] = {"by": c["by"], "to": c["to"], "due": c["due"], "at": "at" in c,
                                            "tw": "tw" in c, "mine": False,
                                            "left": {k: v for k, v in c["what"].items() if v},
                                            **({"work": True} if c["kind"] == "work" else {})}
        elif e.kind == "missed" and d.get("due") is not None and (d["contract"], d["clause"]) in self.open:  # (a
            # delivery that kept missing leaves the clause owed with no due time: the state keeps the last one)
            self.open[(d["contract"], d["clause"])]["due"] = d["due"]
            pay = (d["contract"], self.after.get((d["contract"], d["clause"])))
            if type(d.get("pay_due")) is int and pay in self.open:  # Engine 158: the coin dated after the work
                self.open[pay]["due"] = d["pay_due"]
        elif e.kind == "kept":
            self.open.pop((d["contract"], d["clause"]), None)
            self.come.pop((d["contract"], d["clause"]), None)
        elif e.kind == "breach":
            key = (d["contract"], d["clause"])
            if type(d.get("voids")) is int:
                self.come.pop((d["contract"], d["voids"]), None)
            if type(d.get("pay_void")) is int:  # Engine 158 (F-B): broken work leaves the coin promised after it void
                self.open.pop((d["contract"], d["pay_void"]), None)
            x = self.open.pop(key, None) or self.come.pop(key, None)
            if x is not None:
                self.broken[e.id] = {**x, "key": key}
        elif e.kind == "mended":
            self.broken.pop(d["breach"], None)
        elif e.kind == "receipt" and "toward" in d:
            key = tuple(d["toward"])
            self.paid.setdefault(key, []).append(e.id)
            x = self.open.get(key) or next((b for b in self.broken.values() if b["key"] == key), None)
            if x is not None:
                g = PAID_GOOD.get(d["action"])
                x["left"][g] = x["left"].get(g, 0) - d.get("pays", 0)
                x["left"] = {k: v for k, v in x["left"].items() if v}

    def pick(self, by: int, to: int, g: str):
        """The debt a give of good `g` by `by` to `to` pays toward, as Contracts._pay_pick picks it: the open clause
        due soonest that still owes some `g` (never a promise to bring to a place and hour while it stands, nor an open
        clause on the player's own word), else the latest broken one not made good that does (never the player's half
        of a missed meeting); (contract, clause) or None."""
        due = sorted((x["due"], k[0], k[1]) for k, x in self.open.items()  # (a promise to bring is kept at its place)
                     if x["by"] == by and x["to"] == to and not x["at"] and not x["tw"] and x["left"].get(g, 0) > 0)
        if due:
            return due[0][1], due[0][2]
        bids = [b for b, x in self.broken.items()
                if x["by"] == by and x["to"] == to and not x["mine"] and x["left"].get(g, 0) > 0]
        return self.broken[max(bids)]["key"] if bids else None

    def settle(self, by: int, to: int) -> dict | None:
        """player symmetry: what the player's `settle` from `by` would hand `to` now, as Contracts._settle_what reads
        it from the state: what the open clause due soonest still owes (any but a promise to come), else what the
        latest word broken and not made good still owes (never the player's half of a missed meeting); None with
        neither."""
        due = sorted((x["due"], k[0], k[1]) for k, x in self.open.items() if x["by"] == by and x["to"] == to)
        if due:
            x = self.open[due[0][1:]]
        else:  # (Engine 158: nor broken work, which is made good by working it)
            bids = [b for b, y in self.broken.items() if y["by"] == by and y["to"] == to and not y["mine"]
                    and not y.get("work")]
            x = self.broken[max(bids)] if bids else None
        return None if x is None else {k: x["left"][k] for k in PAID_GOOD.values() if x["left"].get(k, 0)}

    def left(self, key) -> dict | None:
        x = self.open.get(key) or next((b for b in self.broken.values() if b["key"] == key), None)
        return None if x is None else x["left"]

    def covers(self, by: int, to: int, give: dict) -> bool:
        """Whether `give` fully covers any open or broken good debt `by` owes `to` (Contracts._settle_pick)."""
        if not isinstance(give, dict):
            return False
        covered = lambda left: bool(left) and any(left.values()) and all(give.get(k, 0) >= n for k, n in left.items())  # noqa: E731
        return (any(covered(x["left"]) for x in self.open.values() if x["by"] == by and x["to"] == to)
                or any(covered(x["left"]) for x in self.broken.values()
                       if x["by"] == by and x["to"] == to and not x["mine"]))


def paid_violations(sim: Sim, start: int = 0, debts: Debts | None = None) -> list[str]:
    """part B (Steering 2026-12-11 15:35Z, "plan-step gives"; player symmetry, 16:15Z), from the log: a give of a
    good its giver owes the one it hands it to (a villager's or the player's) is paid toward that debt, picked in
    `settle`'s order among the debts that still owe that good (Debts.pick; only within the good, since settle may
    hand another good first): its receipt says so (why "paid", `toward` the clause, `pays` how much of it counted:
    all of it, up to what is still owed), and a give that pays nothing (why "gave") is one of a good it doesn't owe
    them, or a gift handed back (Talk._buy_back, which cites the gift). A typed give of exactly what `settle` would
    hand (Debts.settle, as the log stood) is that settle, never a give paid toward it. A give that pays the last of
    a debt is followed at once by the `kept` (an open clause) or the `mended` (a broken one) that cites it; every
    `kept` and `mended` names the gives that paid toward it (`payments`), and one that hands nothing over itself
    is that one. And from the state: an open clause of goods owes its terms less the gives paid toward it.
    `debts`: a Debts that has seen the log up to `start` (the Checker's); made here when the whole log is read."""
    events, out = sim.events, []
    debts = Debts() if debts is None and start == 0 else debts
    if debts is None:
        return []
    for e in events[debts.n:start]:
        debts.see(e)
    for e in events[start:]:
        d = e.data
        if _SIN.QUESTION_GIFTS and (q := _e156_question_gift_read(events, e)) is not None \
                and not _e156_owes(debts, *q):  # Engine 156 (P0-3b): a gift put as a question waits for a yes
            out.append(f"event {e.id}: a gift of {q[2]} to {q[1]} read from a line put as a question moved before they"
                       " said yes")
        if e.kind == "receipt" and d.get("action") in PAID_GOOD and d["ok"] and d["why"] in ("gave", "paid"):
            g = PAID_GOOD[d["action"]]
            n, want = d.get(g), debts.pick(e.actor, d["to"], g)
            if d["why"] == "gave":
                handed_back = any(events[p].kind == "receipt" for p in e.parents[1:]
                                  if type(p) is int and 0 <= p < e.id)
                if want is not None and not handed_back:
                    out.append(f"event {e.id}: a give of {g} toward nothing, from one who owes {d['to']} {g} ({want})")
                elif _ST.GIVE_SETTLES and _SD.OFFER_GIFT_SETTLES and not handed_back and type(n) is int \
                        and _e156_player_give(events, e) and debts.covers(e.actor, d["to"], {g: n}):
                    out.append(f"event {e.id}: the player's give of {n} {g} to {d['to']} was a gift, though it covered"
                               " what it owed them: it settles that first (Engine 156, P0-2)")
            else:
                left = debts.left(tuple(d.get("toward", ()))) if want is not None else None
                src_p = _e154_event(events, e.parents[0] if e.parents else None, e.id)
                if want is None or tuple(d.get("toward", ())) != want or type(n) is not int \
                        or d.get("pays") != min(n, (left or {}).get(g, 0)):
                    out.append(f"event {e.id}: a give paid toward {d.get('toward')}, not the debt it pays ({want})")
                elif src_p is not None and typed_gift(src_p) and debts.settle(e.actor, d["to"]) == {g: n}:
                    out.append(f"event {e.id}: a typed give of exactly what settle would hand {d['to']}, paid, not settled")
                else:
                    rest = {k: v for k, v in left.items() if v - (d["pays"] if k == g else 0) > 0}
                    nxt = events[e.id + 1] if e.id + 1 < len(events) else None
                    end = "kept" if want in debts.open else "mended"
                    if not rest and (nxt is None or nxt.kind != end or (nxt.data.get("contract"), nxt.data.get("clause"))
                                     != want or e.id not in nxt.parents):
                        out.append(f"event {e.id}: a give that paid the last of {want} without its {end}")
        elif e.kind == "deal" and _SD.OFFER_GIFT_SETTLES and d.get("move") == "offer" and bool(d.get("ok")) \
                and d.get("gets") == {} and e.parents and type(e.parents[0]) is int and 0 <= e.parents[0] < e.id \
                and events[e.parents[0]].kind in ("act", "mind_interpret") \
                and isinstance(d.get("gives"), dict) and not d["gives"].get("things"):
            if debts.covers(d["from"], d["to"], d["gives"]):
                out.append(f"event {e.id}: a gift of {d['gives']} from {d['from']} to {d['to']} that covered an open"
                           " or broken debt")
        elif e.kind in ("kept", "mended"):
            key = (d.get("contract"), d.get("clause"))
            paid = debts.paid.get(key, [])
            if d.get("payments", []) != paid or ("payments" in d and not paid):
                out.append(f"event {e.id}: {e.kind} names the gives {d.get('payments')} that paid toward it, not {paid}")
            elif paid and not _moved(events, d) and paid[-1] not in e.parents:
                out.append(f"event {e.id}: {e.kind} handed over nothing, and cites no give that paid the last of it")
        debts.see(e)
    for r in sim.state.get("contracts", {}).get("open", []):
        for i, c in enumerate(r["clauses"]):
            if c["state"] == "open" and c["kind"] != "come" and "tw" not in c \
                    and {k: v for k, v in c["what"].items() if v} != debts.left((r["id"], i)):
                out.append(f"contract {r['id']} clause {i} owes {c['what']}, not what the log leaves ({debts.left((r['id'], i))})")
    return out


def slot_violations(sim_or_state: Sim | dict) -> list[str]:
    """Replay identifies a queued request by its filing tick, agent and attempt, regardless of queue or due tick."""
    state = sim_or_state if isinstance(sim_or_state, dict) else sim_or_state.state
    seen, out = {}, []
    for path, _ in calls.QUEUES.values():
        for index, flight in state.get(path, {}).items():
            where = f"{path}[{index}]"
            try:
                req = json.loads(flight["req"])
                # The request's tick becomes the landing event's 'filed'.
                key = req["tick"], req["agent_id"], req.get("attempt", 0)
                first = seen.setdefault(key, where)
            except (KeyError, TypeError, ValueError):
                out.append(f"invalid mind request in {where}")
                continue
            if first != where:
                out.append(f"duplicate mind slot {key} in {first} and {where}")
    return out


# A1 and A2 are an independent oracle. A missing registry mark must not also change the test.
ACTIVITIES = ("work", "socialize", "home", "rest", "explore", "shop")
MARKS = ("contract", "vow", "mend", "relay", "owes", "asked", "talk", "good", "come", "stock")
RULE_HOLDERS = {
    "stock": {"shop": "stock"},
    "tell_due": {"tell": "relay"},
    "come_due": {"seek": "come"},
    "deliver_due": {"deliver": "contract", "seek": "vow", "go": "vow"},
    "fetch_due": {"shop": "owes"},
    "mend_due": {"seek": "mend"},
    "trade_due": {"trade": None, "shop": "good"},
    "receipt": {"shop": "good"},
    "sick_news": {"seek": None, "avoid": None, "give_food": None, "give_coin": None},
    **{name: {"stay": "talk"} for name in ("halt", "activity", "said", "spoke", "offered", "came", "kept", "mended")},
}


def agenda_violations(sim: Sim, supplied=None) -> list[str]:
    def event(eid):
        return sim.events[eid] if type(eid) is int and 0 <= eid < len(sim.events) else None

    out = []
    for a in sim.state["agents"]:
        aid, ov, it = a["id"], a["override"], a["intent"]
        if it is not None:
            held = event(it.get("event"))
            # Some scenes supply an ask against the player's possess event between ticks.
            # Only that exact input object and holder can survive a tick without an intent_set.
            if held is None or held.kind != "intent_set" or held.actor != aid:
                original, holder = (supplied or {}).get(aid, (None, None))
                if it is not original or held is None or held is not holder:
                    out.append(f"A5 agent {aid} invalid intent holder {it.get('event')}")
        if ov is None:
            continue
        do, e = ov.get("do"), event(ov.get("event"))
        if e is None:
            out.append(f"A3 agent {aid} missing override holder {ov.get('event')}")
        elif e.origin == "rule":
            if do in ACTIVITIES and not any(key in ov for key in MARKS):
                out.append(f"A1 agent {aid} discretionary rule step {e.kind} {ov}")
            shapes = RULE_HOLDERS.get(e.kind)
            if shapes is not None:
                if do not in shapes or (shapes[do] is not None and shapes[do] not in ov):
                    out.append(f"A2 agent {aid} invalid {e.kind} step {ov}")
                # A3 checks registry agreement, so it deliberately depends on agenda.
                kind = agenda.kind_of(ov, e.kind, e.origin)
                if kind is None:
                    out.append(f"A3 agent {aid} unregistered {e.kind} step {ov}")
                else:
                    k = agenda.KIND[kind]
                    expected = agenda.HOLD if k.mark == "talk" else (
                        agenda.ROUTINE if do == "trade" or k.mark == "good" else agenda.BINDING)
                    if do not in k.dos or (k.mark and k.mark not in ov) or agenda.guard_of(ov) != expected:
                        out.append(f"A3 agent {aid} guard disagrees with {kind} {ov}")
        if "arrived" in ov and (type(ov["arrived"]) is not int or ov["arrived"] not in (0, 1)):
            out.append(f"A4 agent {aid} invalid arrived {ov}")
        if "asked" in ov:
            ask = event(ov["asked"])
            if ask is None or ask.kind != "ask" or ask.actor != aid:
                out.append(f"A4 agent {aid} invalid ask {ov}")
        if "count" in ov and (do not in agenda.GIFTS or type(ov["count"]) is not int or ov["count"] < 1):
            out.append(f"A4 agent {aid} invalid count {ov}")
        if "reserved" in ov or "step_turn" in ov:
            out.append(f"A4 agent {aid} intent fields on override {ov}")
    return out


def intent_violations(sim: Sim, carry: dict | None = None) -> list[str]:
    """A6. Every unclosed intent_set must still be held, including one replaced in its first tick."""
    c = carry if carry is not None else {}
    opened = c.setdefault("open", {})
    for e in sim.events[c.get("n", 0):]:
        if e.kind == "intent_set":
            opened[e.id] = e.actor
        elif e.kind in intents.ENDS and e.parents and opened.get(e.parents[0]) == e.actor:
            opened.pop(e.parents[0], None)
    c["n"] = len(sim.events)
    agents = sim.state["agents"]
    return [f"A6 agent {aid} lost intent_set {eid} without an end" for eid, aid in opened.items()
            if (agents[aid]["intent"] or {}).get("event") != eid]


def state_violations(sim: Sim) -> list[str]:
    st = sim.state
    n = len(st["agents"])
    out = [] if st["market_food"] >= 0 else [f"market_food {st['market_food']}"]
    out += type_violations(st)
    out += contract_violations(sim)
    longest = longest_trip(sim.map)
    for a in st["agents"]:
        aid = a["id"]
        out += map_violations(sim, a, longest)
        if a["inv"]["food"] < 0 or a["inv"]["coin"] < 0:
            out.append(f"agent {aid} inventory {a['inv']}")
        if not all(0 <= v <= 1000 for v in a["needs"].values()):
            out.append(f"agent {aid} needs {a['needs']}")
        for o, r in a["relationships"].items():
            if int(o) == aid or not -1000 <= r["affinity"] <= 1000:
                out.append(f"agent {aid} relationship {o} {r}")
        for b in a["plan"]:
            if not (type(b["start_h"]) is int and type(b["end_h"]) is int and 0 <= b["start_h"] < b["end_h"] <= 24):
                out.append(f"agent {aid} plan block {b}")
        if not (len(a["core"]) <= 6 and all(isinstance(c, str) and len(c) <= 200 for c in a["core"])):
            out.append(f"agent {aid} core {a['core']!r}")
        if "core_refs" in a and not (len(a["core_refs"]) == len(a["core"]) and all(
                isinstance(r, list) and all(set(x) == {"c", "k", "by", "to", "kind", "what", "end"} for x in r)
                for r in a["core_refs"])):  # core-outcome: a line's promises beside it, one list a line
            out.append(f"agent {aid} core_refs {a['core_refs']!r}")
        it = a["intent"]
        if it and not (1 <= len(it["steps"]) <= 4 and 0 <= it["i"] < len(it["steps"])
                       and isinstance(it["goal"], str) and 0 < len(it["goal"]) <= 120):
            out.append(f"agent {aid} intent {it}")
        for s in (it["steps"] if it else []) + ([a["override"]] if a["override"] else []):
            if s["do"] == "stay":  # say-3: an answer's stay, an override where the villager was
                if not (s is a["override"] and s["target"] is None and s["place"] in sim.map["places"]):
                    out.append(f"agent {aid} stay step {s}")
            elif s["do"] == "go":  # the player's go_to (go-to-1): an override on the possessed body, to a place
                # plans-1: or a villager's, to the place of an open come it owes, until that clause is settled.
                # Engine 157 (P1-5): or "as" "recipient", to the place of an open clause owed to it, which it meant to
                # be at (its `meet_will`), until that clause is settled or its hour is over
                rec = next((r for r in sim.state.get("contracts", {}).get("open", []) if r["id"] == s["vow"][0]),
                           None) if s.get("vow") is not None else None
                c = rec["clauses"][s["vow"][1]] if rec is not None else None
                side = ("to", "by") if s.get("as") == "recipient" else ("by", "to")
                if not (s is a["override"] and s["target"] is None and s["place"] in sim.map["places"]
                        and s.get("as") in (None, "recipient")
                        and (sim.state.get("player", {}).get("agent") == aid and "as" not in s if s.get("vow") is None
                             else c is not None and c[side[0]] == aid and c["state"] == "open"
                             and c.get("place") == s["place"]
                             and (s.get("as") is None or c.get("meet_will") == 1 and "at" in c))):
                    out.append(f"agent {aid} go step {s}")
            elif s["do"] == "roam":  # walk-1: the possessed body stands where the player walked it
                if not (s is a["override"] and s["target"] is None and "at" in a
                        and sim.state.get("player", {}).get("agent") == aid):
                    out.append(f"agent {aid} roam step {s}")
            elif s["do"] == "work_at":  # make-work-real: the possessed body works the source it named
                if not (s is a["override"] and s["target"] is None and sim.source(s.get("source")) is not None
                        and sim.state.get("player", {}).get("agent") == aid):
                    out.append(f"agent {aid} work_at step {s}")
            elif s["do"] not in STEP_DOS and not (s["do"] in RULE_STEPS and s is a["override"]):
                out.append(f"agent {aid} step {s}")
            elif s["do"] in PERSON_STEPS + RULE_STEPS:
                if not (type(s["target"]) is int and 0 <= s["target"] < n and s["target"] != aid):
                    out.append(f"agent {aid} step target {s}")
            elif s["target"] is not None:
                out.append(f"agent {aid} step target {s}")
        if not (a["asleep"] or not a["override"] or a["override"]["left"] > 0):
            out.append(f"agent {aid} override {a['override']}")
        out += claim_violations(sim, a)
    out += _e154_relay_state_violations(sim)  # (Engine 154, review of round 13)
    return out


CLAIM_KEYS = {"id", "origin", "by", "to", "k", "x", "quote", "about", "from", "tick", "hops", "what"}


def _free_log(events: list[Event]) -> bool:
    """free-body: whether the log is a world's whose hold is free (its genesis holds the stake's `free`), where the
    hour after an order, in which the rules leave a held body alone, never ends."""
    g = events[0] if events else None
    return g is not None and g.kind == "genesis" and bool(
        g.data.get("population", {}).get("stakes", {}).get("hold", {}).get("free"))


def free_violations(sim: Sim, start: int = 0) -> list[str]:
    """free-body: in a world whose hold is free, the body a player holds is awake, and since `start` the world has
    started nothing for it and ended nothing: no `handback`, no step of its own day or walk home to bed (an
    `activity` marked `idle` or `bedtime`), no act refused for the hour ("bedtime", "falling asleep"), and a `sleep`
    of its own (a reflection that was out when the player took it) is followed at once by the `wake` that cites it;
    and no rule `talk` or `snub` is with it (Steering 2026-12-10 14:08Z).
    A possess applies before its tick's turns, so every event of the body's in a tick it ends held is the held
    body's."""
    p = sim.state.get("player")
    if p is None or not sim._free_hold():
        return []
    b, events = p["agent"], sim.events
    out = [f"agent {b}: a body held free is asleep"] if sim.state["agents"][b]["asleep"] else []
    for e in events[max(start, p["event"]):]:
        if e.kind in ("talk", "snub") and b in (e.actor, e.data.get("with")):
            out.append(f"event {e.id}: a rule {e.kind} with a body held free")
        if e.actor != b:
            continue
        d = e.data
        if e.kind == "handback" or e.kind == "activity" and (d.get("idle") or d.get("bedtime")) \
                or e.kind == "receipt" and d.get("why") in ("bedtime", "falling asleep"):
            out.append(f"event {e.id}: {e.kind} {d} of a body held free")
        elif e.kind == "sleep":
            nxt = next((x for x in events[e.id + 1:] if x.actor == b and x.kind != "day_rhythm"), None)  # its wake draw
            if nxt is None or nxt.kind != "wake" or nxt.parents != [e.id] or not nxt.data.get("free"):
                out.append(f"event {e.id}: a body held free slept and wasn't woken")
    return out


def _tw_released(events, line: Event, upto: int) -> bool:
    """two-way: whether the hold the player's line was said under (its `said` cites the act, the act its possess) was
    released before event `upto`. A possess while a body is held releases it first, so every hold ends in a release."""
    act = _e154_event(events, line.parents[0], line.id) if line.parents else None
    hold = (act.parents[0] if act is not None and act.kind == "act" and act.origin == "player"
            and act.parents and type(act.parents[0]) is int and 0 <= act.parents[0] < act.id else None)
    return hold is None or any(x.kind == "release" and x.parents and x.parents[0] == hold
                               for x in events[line.id + 1:upto])


def release_violations(events, start: int, released: dict) -> list[str]:
    """The release fault (Steering 2026-12-11 02:23Z): no act the player made under a hold is carried on after that
    hold's release. From `start` on, no event cites a player's act once the release of the possess the act was made
    under is in the log; a step it started ends at the release with its receipt "dropped at release", before the
    release. `released` maps each possess to its release, kept across calls (from 0 at the first)."""
    out = []
    for e in events[start:]:
        for pid in e.parents:
            if type(pid) is not int or not 0 <= pid < e.id:
                continue
            act = events[pid]
            if act.kind == "act" and act.origin == "player" and act.parents and type(act.parents[0]) is int \
                    and released.get(act.parents[0], e.id) < e.id:
                out.append(f"event {e.id}: {e.kind} {str(e.data)[:80]} carries on act {pid} after its hold's release "
                           f"{released[act.parents[0]]}")
        if e.kind == "release" and e.origin == "player" and e.parents and type(e.parents[0]) is int:
            released[e.parents[0]] = e.id
    return out

LIFE_EVENTS = ("mind_turn", "mind_dawn", "life", "trigger", "spoke")


def _clause_open(events, cid: int, by: int, to: int, before: int) -> bool:
    """Whether contract `cid` holds a clause of goods by `by` to `to` that was still open as event `before` was
    written: made open, and neither kept nor broken since."""
    ended = {x.data["clause"] for x in events[cid + 1:before]
             if x.kind in ("kept", "breach") and x.data.get("contract") == cid}
    return any(x["by"] == by and x["to"] == to and x["kind"] != "come" and x.get("state", "open") == "open"
               and i not in ended for i, x in enumerate(events[cid].data["clauses"]))


def _clause_dues(events, cid: int, by: int, to: int, before: int) -> list:
    """The due times, as event `before` was written, of contract `cid`'s clauses of goods by `by` to `to` that were
    still open then: the contract's own, or the one the clause's latest `missed` gave it (None: owed with no due time)."""
    ended, due = set(), {}
    for x in events[cid + 1:before]:
        if x.kind in ("kept", "breach") and x.data.get("contract") == cid:
            ended.add(x.data["clause"])
        elif x.kind == "missed" and x.data.get("contract") == cid:
            due[x.data["clause"]] = x.data["due"]
    return [due.get(i, x["due"]) for i, x in enumerate(events[cid].data["clauses"])
            if x["by"] == by and x["to"] == to and x["kind"] != "come" and x.get("state", "open") == "open"
            and i not in ended]


def living_violations(sim: Sim, start: int = 0) -> list[str]:
    """living-1: what the log holds of villagers' own turns since event `start`, re-derived from the log alone.
    A world without the stake has no `life` on anyone and none of the layer's events. With it:
    one writer a body: no rule `talk` or `snub` is with a villager within the stake's `lock` ticks of a line said to
    it (`said`, `spoke`) or by it (`reply`, `spoke`); one responder a line: no own turn's line (a `spoke` that
    answers none) comes within `once` ticks of such a line; every `spoke` is a turn's (its first parent the
    speaker's own `mind_turn`), to someone else, in the engine's quoted form; a `remind` (a `spoke` with `owed`)
    cites only what its listener owes its speaker as the line is said: a contract with a clause of goods by the one
    to the other still open then, or a breach of the one's to the other that nothing mended before it; a turn whose action is `talk` moved nothing (the events
    that cite it are its line, its own writes and its own receipt); `trigger` events are of villagers the stake
    names; and each villager's private state is whole."""
    cfg, events, agents = sim.state.get("stakes", {}).get("living"), sim.events, sim.state["agents"]
    if cfg is None:
        out = [f"agent {a['id']} has a life without the stake" for a in agents if "life" in a]
        return out + [f"event {e.id}: {e.kind} without the living stake" for e in events[start:] if e.kind in LIFE_EVENTS]
    out = []
    aided = {"aided"} if sim.state.get("stakes", {}).get("standing") is not None else set()  # Engine 157 K2 (Living._aid)
    for a in agents:
        lf = a.get("life")
        if not isinstance(lf, dict) or set(lf) - aided != set(new_life(cfg)) or len(lf["triggers"]) > cfg["waits"] \
                or any(t["when"] not in LIFE_WAITS or (t["when"] == "see") != (t["who"] is not None) for t in lf["triggers"]):
            out.append(f"agent {a['id']} life {lf}")
    if start >= len(events):
        return out
    back = events[start].tick - max(cfg["lock"], cfg["once"], cfg.get("press", 0))
    i0 = start
    while i0 > 0 and events[i0 - 1].tick >= back:
        i0 -= 1
    lines = {}  # villager -> [(tick, event id)] of the lines said to it or by it
    tensions = {}  # living-2: (villager, tension) -> the tick it last woke the villager
    for e in events[i0:]:
        d = e.data
        if e.id >= start and e.kind in ("talk", "snub"):
            for x in (e.actor, d.get("with")):
                if any(0 <= e.tick - t <= cfg["lock"] for t, _ in lines.get(x, ())):
                    out.append(f"event {e.id}: a rule {e.kind} with villager {x} inside an exchange")
        if e.id >= start and e.kind == "trigger" and not (cfg["who"] == "all" or e.actor in cfg["who"]):
            out.append(f"event {e.id}: a trigger of a villager the stake doesn't name")
        if e.kind == "trigger" and d["when"] == "tension":  # living-2: a wake-up the ledger itself states
            key, cid = d.get("key", ""), d.get("cites")
            c = events[cid] if isinstance(cid, int) and 0 <= cid < e.id else None
            kind, _, other = key.partition(":")
            ok = cfg["triggers"] in TENSE and c is not None and e.parents == [cid] and other == str(d["who"]) and (
                kind == "owed" and c.kind == "breach" and c.actor == d["who"] and c.data["to"] == e.actor
                and not any(x.kind == "mended" and x.data["breach"] == cid for x in events[cid + 1:e.id])
                or kind == "owed" and c.kind == "contract"
                and any(due is None or due < e.tick for due in _clause_dues(events, cid, d["who"], e.actor, e.id))
                or kind == "owing" and c.kind == "contract"
                and any(due is not None and 0 <= due - e.tick <= cfg["soon"]
                        for due in _clause_dues(events, cid, e.actor, d["who"], e.id)))
            last = tensions.get((e.actor, key))
            if e.id >= start and not (ok and (last is None or e.tick - last >= cfg["press"])
                                      and agents[e.actor]["life"]["raised"].get(key, -1) >= e.tick):
                out.append(f"event {e.id}: a tension {d} the ledger doesn't state, or raised again too soon")
            tensions[(e.actor, key)] = e.tick
        if e.id >= start and e.kind == "spoke":
            turn = _e154_event(events, e.parents[0], e.id) if e.parents else None
            if turn is None or turn.kind != "mind_turn" or turn.actor != e.actor or d["to"] == e.actor \
                    or '"' in d["text"] or len(d["text"]) > LIFE_SAY_CHARS or not d["text"]:
                out.append(f"event {e.id}: spoke {d} is no turn's line")
            if d.get("re") is None and any(0 <= e.tick - t <= cfg["once"] for t, _ in lines.get(e.actor, ())):
                out.append(f"event {e.id}: an own turn's line inside an exchange of villager {e.actor}")
            if not (cfg["who"] == "all" or e.actor in cfg["who"]) and d.get("re") is None:
                out.append(f"event {e.id}: an own line of a villager the stake doesn't name")
            for cid in d.get("owed", ()):
                c = events[cid] if type(cid) is int and 0 <= cid < e.id else None
                ok = c is not None and cid in e.parents and (
                    c.kind == "contract" and _clause_open(events, cid, d["to"], e.actor, e.id)
                    or c.kind == "breach" and c.actor == d["to"] and c.data["to"] == e.actor
                    and not any(x.kind == "mended" and x.data["breach"] == cid for x in events[cid + 1:e.id]))
                if not ok:
                    out.append(f"event {e.id}: a remind cites {cid}, which its listener doesn't owe its speaker")
        p0_mt = _e154_event(events, e.parents[0], e.id) if e.parents else None
        if e.id >= start and e.kind == "mind_turn" and p0_mt is not None and p0_mt.kind == "spoke":
            line = p0_mt  # living-2: the line a turn answers was said to it, and still takes an answer
            if line.data["to"] != e.actor or line.data["depth"] >= cfg["max_depth"]:
                out.append(f"event {e.id}: a turn answers line {line.id}, which is not one it may answer")
        if e.id >= start and e.kind == "mind_turn":
            try:
                reply = json.loads(e.mind["raw_output"])
            except ValueError:
                reply = None
            if isinstance(reply, dict) and reply.get("action") == "talk":
                kids = [x for x in events[e.id + 1:] if x.parents[:1] == [e.id]]
                if any(not (x.kind in ("spoke", "life") or x.kind == "receipt" and x.data["action"] in ("talk", "turn", "say"))
                       for x in kids):
                    out.append(f"event {e.id}: a talk turn moved something")
        if e.kind == "said":
            lines.setdefault(d["with"], []).append((e.tick, e.id))
        elif (e.kind == "reply" and d.get("says")) or _said_back(e):  # R4: a line said back, as its reply was
            lines.setdefault(e.actor, []).append((e.tick, e.id))
        elif e.kind == "spoke":
            for x in (e.actor, d["to"]):
                lines.setdefault(x, []).append((e.tick, e.id))
    return out


class _IdleTurns(Sim):
    """Recover the decision point, before replies change activity, possession, or an unlogged override.
    Replay recorded inputs up to the latest reconnect or step wait being checked. The
    candidate, pressure and cooldown checks below use the source log, never this world's choice.
    """

    def __init__(self, genesis):
        from .minds import ReplayMind
        pop = genesis["population"]
        self.recorded = ReplayMind([])
        super().__init__(genesis["seed"], len(pop["agents"]), self.recorded, genesis=pop, order=genesis["order"])
        self.ready, self.read = {}, 0

    def _reconnect(self, a):
        # Reached only after all higher-priority candidates and turn gates. Check idleness here,
        # independently of the returned want. Overrides can expire without emitting a receipt.
        key = (self.state["tick"], a["id"], len(self.events))
        if key in self.checking and not a["asleep"] and a["activity"] != "work" and not a["intent"] \
                and not a["override"] and not self._possessed(a):
            horizon = key[0] + max(self._life()["soon"], (self._contract_params() or {}).get("window", 0))
            due = {x for r in self._contracts() for c in r["clauses"]
                   if c["state"] == "open" and not c.get("owed") and c.get("at", c["due"]) <= horizon
                   for x in (c["by"], c["to"])}
            if a["id"] not in due:
                self.ready[key] = {b["id"] for b in self.state["agents"]
                                   if not b["asleep"] and b["id"] not in due and self._near(a, b)}
        return super()._reconnect(a)

    def check(self, events, tick):
        from .minds import ReplayMind
        actions = {}
        self.ready.clear()
        new = events[self.read:]
        self.checking = {(e.tick, e.actor, e.id) for e in new if e.kind == "trigger" and e.data.get("kind") == "reconnect"}
        self.recorded.record.update(ReplayMind([e for e in new if e.origin == "mind"]).record)
        for e in new:
            if e.origin == "player":
                actions.setdefault(e.tick, []).append({"kind": e.kind, **e.data})
        self.run_until(tick + 1, actions)
        self.read = len(events)


def _reconnect_ok(e, events, c):
    from .rng import Rng
    a, tick, d = e.actor, e.tick, e.data
    genesis = events[0].data
    person = genesis["population"]["agents"][a]
    pressure = min(499, person["need_weights"]["belonging"] + person["traits"]["extraversion"] // 4)
    available = c["idle"].ready.get((tick, a, e.id))
    if pressure < 300 or c["day"].get(a) == tick // TICKS_PER_DAY or not available:
        return False
    rng = Rng(genesis["seed"])
    candidates = [(rng.at(f"reconnect:{a}:{other}", tick, 0, 2**63 - 1), other, last)
                  for other, last in c["contact"].get(a, {}).items()
                  if other in available and tick - events[last].tick >= TICKS_PER_DAY and last not in c["used"]]
    if not candidates:
        return False
    _, who, last = min(candidates)
    if e.origin != "rule" or e.parents != [0, last] or d != {
            "when": "want", "kind": "reconnect", "who": who, "key": f"reconnect:{who}",
            "stream": f"reconnect:{a}:{who}", "index": tick, "cites": last, "pressure": pressure, "do": ""}:
        return False
    c["used"].add(last)
    c["day"][a] = tick // TICKS_PER_DAY
    return True


class _PlanSteps:
    """Rebuild the current intent and its one permitted execution from events, including held asks."""

    def __init__(self):
        self.live, self.reserved, self.filed, self.turns = {}, {}, {}, {}
        self.waited = {}
        self.debts = Debts()
        self.player = None
        self.asleep, self.spoken, self.acted, self.where = set(), {}, {}, {}

    def see(self, e, events, cfg, named):
        a, d, k = e.actor, e.data, e.kind
        p = e.parents[0] if e.parents else None
        if k in ("activity", "arrive", "wake", "moved"):
            self.where[a] = d["place"] if d.get("arrive", e.tick) == e.tick else None
        if k == "possess":
            self.player = a
        elif k == "release":
            self.player = None
        elif k == "sleep":
            self.asleep.add(a)
        elif k == "wake":
            self.asleep.discard(a)
        elif k == "said":
            self.spoken[d["with"]] = e.tick
        elif k == "reply" and d.get("says"):
            self.spoken[a] = e.tick
        elif k == "spoke":
            listener = self.reserved.get(d["to"], {})
            if "file" in listener and "turn" not in listener and self.player != d["to"]:
                return "spoke over a pending step"
            self.spoken[a] = self.spoken[d["to"]] = e.tick
        elif k in ("mind_answer", "mind_deliberate"):
            self.acted[a] = e.tick
        elif k == "intent_set":
            self.live[a] = (e.id, 0)
        elif k == "intent_done":
            self.live.pop(a, None)
        r = self.reserved.get(a)
        if k == "trade_due" and r and "ask" not in r:
            return "supply trip interrupted a reserved step"
        if k == "step_reserved":
            i, target, do = d.get("i"), d.get("target"), d.get("do")
            if not (cfg.get("plan_steps") and named(a) and self.player != a and e.origin == "rule" and not r
                    and self.live.get(a) == (p, i) and events[p].actor == a and events[p].origin == "rule" and e.parents == [p] and type(i) is int
                    and 0 <= i < len(events[p].data["steps"]) and do in PERSON_STEPS and do in INSTANT_STEPS + REACH_STEPS
                    and type(target) is int and 0 <= target < len(events[0].data["population"]["agents"]) and target != a
                    and events[p].data["steps"][i] == {"do": do, "target": target}
                    and len(events[p].parents) == 1 and 0 <= events[p].parents[0] < p
                    and events[events[p].parents[0]].kind == "mind_deliberate"
                    and events[events[p].parents[0]].origin == "mind" and events[events[p].parents[0]].actor == a
                    and type(d.get("until")) is int and e.tick < d["until"] <= e.tick + DEFAULT_STEP_TICKS
                    and "debt" in d and d["debt"] == self.debt(a, d)):
                return "duplicate or ungrounded step reservation"
            self.reserved[a] = {"res": e}
        elif k == "trigger" and d.get("when") == "step":
            if e.origin != "rule" or not r or "file" in r or e.parents != r["res"].parents + [r["res"].id] \
                    or d.get("cites") != r["res"].id or d.get("who") != r["res"].data["target"] \
                    or d.get("do") != r["res"].data["do"] or e.tick >= r["res"].data["until"] \
                    or self.player == a or e.tick - self.spoken.get(a, -TICKS_PER_DAY) <= cfg["once"]:
                return "ungrounded step turn"
            r["file"] = e
            self.filed[e.id] = r
        elif k == "step_wait":
            f = self.filed.get(p)
            if not f or e.origin != "rule" or e.parents != [p] or d or "turn" in f or f["file"].tick + 1 != e.tick \
                    or self.reserved.get(f["res"].actor) is not f or f["res"].data["target"] != a \
                    or a in self.live or a == self.player or a in self.asleep or self.where.get(a) is None \
                    or self.where[a] != self.where.get(f["res"].actor) or e.tick - self.waited.get(a, -TICKS_PER_DAY) <= LISTEN_TICKS:
                return "ungrounded or repeated step wait"
            self.waited[a] = e.tick
        elif k == "mind_turn" and "reserved" in d and p not in self.filed:
            return "step reply without its trigger"
        elif k == "mind_turn" and p in self.filed:
            f = self.filed[p]
            if e.origin != "mind" or e.parents != [p] or a != f["res"].actor or "turn" in f or d.get("reserved") != f["res"].id \
                    or d.get("filed") != events[p].tick or e.tick != events[p].tick + 1:
                return "duplicate or stale step reply"
            f["turn"] = e
            self.turns[e.id] = f
        elif k in ("intent_step", "intent_failed", "intent_dropped"):
            if self.live.get(a) != (p, d.get("i")):
                return "duplicate or stale intent outcome"
            if k == "intent_step":
                self.live[a] = (p, d["i"] + 1)
            else:
                self.live.pop(a)
            if r:
                self.reserved.pop(a)
                if k == "intent_dropped":
                    if "result" in r or "ask" in r:
                        return "dropped a committed step"
                else:
                    result = r.get("result")
                    if not result or e.parents != [p, r["res"].id] or d.get("do") != r["res"].data["do"] \
                            or result.tick != e.tick or (result.data.get("ok", True) != ("why" not in d)) \
                            or not result.data.get("ok", True) and d.get("why") != result.data.get("why"):
                        return "step ended without its result"
            elif len(e.parents) > 1 or k == "intent_step" and d.get("do") in PERSON_STEPS and d["do"] != "avoid" \
                    and named(a) and self.player != a:
                return "step ended without reservation"
        elif k == "receipt" and d.get("action") == "say" and d.get("why") == "busy" and "to" in d:
            target = d["to"]
            listener = self.reserved.get(target, {})
            turn = events[p] if type(p) is int and 0 <= p < e.id else None
            if "file" not in listener or "turn" in listener or target == self.player or e.origin != "rule" or d["ok"] \
                    or e.parents != [p, listener["file"].id] or not turn or turn.kind != "mind_turn" or turn.actor != a \
                    or turn.tick != e.tick or not _field(turn, "say") or not listener["file"].tick <= e.tick <= listener["file"].tick + 1 \
                    or _field(turn, "say_to") != events[0].data["population"]["agents"][target]["name"] \
                    or p in self.turns and (not self.turns[p].get("valid") or self.turns[p]["res"].data["target"] != target):
                return "ungrounded busy listener"
        elif k in ("ask", "receipt", "meet", "spoke", "life") and p in self.turns:
            f = self.turns[p]
            res, turn = f["res"], f["turn"]
            target, do = res.data["target"], res.data["do"]
            name = events[0].data["population"]["agents"][target]["name"]
            if a != res.actor:
                return "wrong step actor"
            if k in ("spoke", "life"):
                if not f.get("valid") or e.tick != turn.tick \
                        or k == "spoke" and (d["to"] != target or _field(turn, "say_to") != name):
                    return "stale or misdirected step words"
            elif f is not r or "result" in r:
                return "duplicate or stale step act"
            elif k == "receipt" and d["action"] == "turn" and not d["ok"]:
                if res.id not in e.parents or "ask" in r:
                    return "ungrounded step failure"
                r["result"] = e
                r["valid"] = d["why"] == "declined" and _field(turn, "action") == "decline"
            else:
                held = r.get("ask")
                if _field(turn, "action") != "proceed" or _field(turn, "target") != name \
                        or (k == "meet") != (do == "seek") or d.get("action", do) != do \
                        or d.get("with", d.get("victim", d.get("to", target if not d.get("ok", True) else None))) != target \
                        or held and (k != "receipt" or held not in e.parents) \
                        or not held and (e.tick != turn.tick or e.tick > res.data["until"] or self.player == a
                                         or a in self.asleep or target in self.asleep or self.acted.get(a) == e.tick
                                         or target != self.player and (self.where.get(a) is None or self.where.get(a) != self.where.get(target))
                                         or self.spoken.get(a, -1) >= turn.tick - 1 or res.data["debt"] != self.debt(a, res.data)):
                    return "stale or wrong-target step act"
                if k == "ask":
                    r["ask"] = e.id
                else:
                    r["result"] = e
                r["valid"] = True
        elif r and p == r["res"].parents[0] and k in ("receipt", "ask", "meet"):
            if k != "receipt" or d["action"] != "turn" or d["ok"] or e.parents != [p, r["res"].id] or "file" in r:
                return "mechanical act on a reserved step"
            r["result"] = e
        elif k in ("receipt", "ask", "meet") and type(p) is int and 0 <= p < e.id and events[p].kind == "intent_set" \
                and named(a) and self.player != a and (k != "receipt" or d.get("action") in PERSON_STEPS):
            return "person step bypassed its turn"
        self.debts.see(e)

    def debt(self, a, d):
        if d["do"] in PAID_GOOD:
            key = self.debts.pick(a, d["target"], PAID_GOOD[d["do"]])
            if key:
                bid = next((b for b, x in self.debts.broken.items() if x["key"] == key), None)
                return [*key, bid, self.debts.left(key)]

    def unfinished(self, sim):
        asks = {q["event"] for q in sim.state.get("player", {}).get("asks", ())}
        for ag in sim.state["agents"]:
            a, it = ag["id"], ag["intent"] or {}
            if ag["life"].get("step_wait") != self.waited.get(a, -TICKS_PER_DAY):
                yield f"agent {a}: step wait differs from the log"
            r = self.reserved.get(a, {})
            if it.get("step_turn") != (r["file"].id if "file" in r and "turn" not in r else None):
                yield f"agent {a}: step turn differs from the log"
            if not r:
                if "reserved" in it:
                    yield f"agent {a}: step reservation without event"
                continue
            res = r["res"]
            if it.get("reserved") != res.id or (it["event"], it["i"]) != self.live.get(a) or "result" in r \
                    or ("ask" in r and (it.get("asked") != r["ask"] or r["ask"] not in asks)) \
                    or "ask" not in r and ("turn" in r or sim.state["tick"] > res.data["until"]
                                          or "file" in r and not any(f["parents"] == [r["file"].id]
                                                                      for f in sim.state.get("living_out", {}).values())):
                yield f"event {res.id}: abandoned step reservation"


def wants_violations(sim: Sim, start: int = 0, carry: dict | None = None, inv_before: dict | None = None) -> list[str]:
    """mind-wants (Steering 2026-12-11 12:53Z, bars 1 and 2 of plan/three-cores-steering.md): under triggers "wants" a
    villager's intentions are a cache of the log, and each of its own turns has a cause the log holds. Re-derived from
    the log alone: every own turn (a mind_turn of a villager the stake names) cites one `trigger` of its own that the
    ledger, an intention, what was done to it or a need wakes it for, or the line it answers, or the turn whose seek
    found the one it is with; no dawn call and no moment it set itself. A turn can write one intention per person
    in its own words. With persistence an answer can write only about the speaker. Both can end one (done,
    dropped, changed: the new one follows at once). It can also end by being one too many (crowded: the oldest), or held
    `keep` days at a wake (lapsed, and every such one lapses); never otherwise. A wake for an intention cites it and
    comes `press` ticks after it was set or last woke it; what was done to it cites the occasion its feelings moved
    on, once; a need's pressure is its value / 2 + its own weight, at or over its line, and so is an adult of its
    family's hunger with its kin_care; a pressure is its traits'.
    aim_on (the row): an intention may name a side of the ledger between the two (MINE: what it owes them; THEIRS:
    what they owe it) only while the log holds a debt of goods on that side (an open clause of goods, or a word of
    goods broken and not made good); it never wakes its holder once that side is clear, and it ends "settled" only
    with the side clear, citing the last `kept` or `mended` on that side since it was set (none to cite: a ledger
    fault); in the state, no intention is held on a side the log has clear.
    aim_comes (its row, with aim_on's): a side may also be a promise to come between the two (COME_MINE: its own to
    them; COME_THEIRS: theirs to it), named only while the log holds an open clause to come that way; it ends
    "settled" only once none is open, citing the last `kept` or `breach` of a clause to come that way since it was set
    (for a meeting's other half that fell away with the first's breach, that breach).
    aim_trade (Engine 157, F3b; its row, with aim_on's): a side may also be a trade with them ("sell:GOOD": it holds
    some of the good and their trade uses it; "buy:GOOD": their trade makes it and its own uses it), named, and waking
    its holder, only while it can be had so (Living._trade_open: what the seller holds read from the log, from
    `inv_before`, the holdings as the tick the Checker reads opened, or from genesis); it ends "settled" only citing
    the first transfer of that good that way between the two since it was set (sim_living.handed; a theft is none),
    and one such transfer older than the last tick ends it by then. A trade that can no longer be had stays held.
    The stored intentions and `raised` equal what the log gives. Read from the log's start (or where `carry` left
    off); events from `start` on are reported."""
    cfg = sim.state.get("stakes", {}).get("living") or {}
    events, agents = sim.events, sim.state["agents"]
    if cfg.get("triggers") != WANTS:
        return [f"event {e.id}: {e.data.get('when')} trigger without triggers wants" for e in events[start:]
                if e.kind in ("step_reserved", "step_wait") or e.kind == "trigger" and e.data.get("when") in ("want", "aim", "step")] \
            + [f"event {e.id}: an intention without triggers wants" for e in events[start:]
               if e.kind == "life" and ("aim" in e.data or "aim_end" in e.data)]
    from .sim_base import TICKS_PER_DAY
    named = lambda i: cfg["who"] == "all" or i in cfg["who"]  # noqa: E731
    c = carry if carry is not None else {}
    if not c:
        c.update(n=0, aims={}, raised={}, taken=set(), decided=set(), ended=set(), debts={}, closer={}, comes={},
                 come_closer={}, steps=_PlanSteps() if cfg.get("plan_steps") else None,
                 contact={}, used=set(), day={}, idle=None, ill_src={})
    on = cfg.get("aim_on") == 1
    comes_on = on and cfg.get("aim_comes") == 1  # aim_comes: its row rides aim_on's
    trades_on = on and cfg.get("aim_trade") == 1  # aim_trade (Engine 157): its row rides aim_on's too
    items = (sim.state.get("stakes", {}).get("goods") or {}).get("items", {})
    walk_from = c["n"]  # the first event this call reads: under the Checker, the tick's first (inv_before its start)
    moved = c.setdefault("moved", {})  # aim_trade: a trade intention's event -> the first transfer that way since
    debts, closer = c["debts"], c["closer"]  # aim_on: (by, to) -> the debt of goods the log holds; its last closer
    comes, come_closer = c["comes"], c["come_closer"]  # aim_comes: (by, to) -> the open clauses to come; their last end

    def pair(s, me, other):
        return (me, other) if s in (MINE, COME_MINE) else (other, me)

    def side(me, other, s):  # aim_on: what the log holds on that side between them (empty: clear)
        return (comes if s in COME_SIDES else debts).get(pair(s, me, other), set())

    def trade_open(me, other, s, upto):  # aim_trade: Living._trade_open, as the log gives it just before `upto`
        how, good = trade_side(s) or ("", "")
        if not trades_on or good not in items or type(other) is not int or not 0 <= other < len(agents):
            return False
        seller, buyer = (me, other) if how == TRADE_SELL else (other, me)
        if agents[buyer]["role"] not in items[good]["users"]:
            return False
        if how == TRADE_BUY:
            return items[good]["maker"] == agents[seller]["role"]
        have = _inv_at(inv_before if walk_from else None, events, walk_from, upto, seller, good)
        return have is None or have >= 1  # a holding the log can't give (a walk begun mid-log, no inv_before) isn't held against it

    def open_side(me, other, s, upto):  # aim_on's side, or aim_trade's trade, open just before event `upto`
        return trade_open(me, other, s, upto) if trade_side(s) is not None else bool(side(me, other, s))

    def trade_moved(e):  # aim_trade: the held trade intentions transfer `e` is the first to settle
        x = handed(events, e)
        if x is None or x[4] == "stole" or x[0] == x[1]:
            return
        frm, to, gives, back = x[:4]
        for me, other in ((frm, to), (to, frm)):
            aim = c["aims"].get(me, {}).get(other) if isinstance(me, int) else None
            how, good = trade_side((aim or {}).get("on")) or ("", "")
            if not how or aim["event"] in moved or aim["event"] >= e.id:
                continue
            n = ((gives if me == frm else back) if how == TRADE_SELL else (back if me == frm else gives)).get(good, 0)
            if type(n) is int and n >= 1:
                moved[aim["event"]] = e.id

    def author(p, e, x):
        if p is None or p.actor != e.actor:
            return False
        if p.kind == "mind_turn":
            return True
        if not (cfg.get("persistence") and named(e.actor) and p.kind == "mind_answer" and p.tick == e.tick
                and isinstance(p.data.get("agenda"), dict) and bool(p.parents)
                and all(type(i) is int and 0 <= i < p.id for i in p.parents)
                and all(events[i].parents[:1] == p.parents[:1] and (
                        events[i].kind in ("mind_interpret", "mind_decide") and events[i].actor == e.actor
                        or events[i].kind == "unheld" and events[i].data.get("to") == e.actor)
                        for i in p.parents[1:])):
            return False
        line = events[p.parents[0]]
        if line.kind not in ("said", "offered") or line.data.get("with") != e.actor:
            return False
        if x.get("why") == "crowded":  # the oldest can be about someone other than this speaker
            prev = events[e.id - 1]
            return prev.parents == [p.id] and prev.actor == e.actor and "aim" in prev.data
        raw = _field(p, "aim")
        if x.get("who") != line.actor or not isinstance(raw, str) or not raw.strip():
            return False
        words = " ".join(raw.split())
        end = AIM_END.match(words)
        if end:
            return x.get("why") == ("done" if end[1].lower() == "done" else "dropped") and \
                x.get("words", "") == (end[2] or "")[:AIM_CHARS]
        if x.get("why") == "changed":
            return True  # the following set must have this same parent and speaker
        label = _field(p, "aim_on")
        pick = p.data["agenda"].get(label) if isinstance(label, str) else None
        if pick is not None and not (isinstance(pick, list) and len(pick) == 2 and pick[0] == line.actor):
            return False
        on_side = pick[1] if pick and open_side(e.actor, line.actor, pick[1], e.id) else None
        return x.get("do") == words[:AIM_CHARS].rstrip() and x.get("on") == on_side

    def closed(s, me, other):  # what ended that side last: aim_on's kept or mended, aim_comes' kept or breach
        return (come_closer if s in COME_SIDES else closer).get(pair(s, me, other), -1)
    out = []
    proactive = cfg.get("proactive")
    new = events[c["n"]:]
    if (c["steps"] and any(e.kind == "step_wait" for e in new)) or (
            proactive and any(e.kind == "trigger" and e.data.get("kind") == "reconnect" for e in new)):
        from .minds import ReplayDivergence
        if c["idle"] is None:
            c["idle"] = _IdleTurns(events[0].data)
        try:
            c["idle"].check(events, sim.state["tick"] - 1)
            # A plan block, override or delivery can preclude waiting without an event of its own.
            recovered = c["idle"].events
            for e in new:
                if e.kind == "step_wait" and (e.id >= len(recovered) or recovered[e.id] != e):
                    out.append(f"event {e.id}: not an idle departure")
        except ReplayDivergence as exc:
            out.append(f"cannot recover idle turns: {exc}")
    for e in new:
        d, rep, a = e.data, e.id >= start, e.actor
        if e.kind == "sick":
            c["ill_src"][a] = e.id
        elif e.kind == "recover":
            c["ill_src"].pop(a, None)
        if proactive and e.kind in FEEL_TALK and (e.kind != "reply" or d.get("says") and not d.get("apart")):
            other = d.get("to", d.get("with"))
            if type(other) is int and 0 <= other < len(agents) and a != other:
                for x, y in ((a, other), (other, a)):
                    if named(x):
                        c["contact"].setdefault(x, {})[y] = e.id
        held = c["aims"].setdefault(a, {}) if isinstance(a, int) else {}
        bad = None
        if c["steps"]:
            problem = c["steps"].see(e, events, cfg, named)
            if problem and rep:
                out.append(f"event {e.id}: {problem}")
        elif rep and (e.kind in ("step_reserved", "step_wait") or e.kind == "mind_turn" and "reserved" in d):
            out.append(f"event {e.id}: reservation without plan_steps")
        if on and e.kind == "contract":  # aim_on: each open clause of goods is a debt, by -> to
            for i, cl in enumerate(d.get("clauses") or ()):
                if cl.get("kind") not in ("come", "work") and cl.get("state", "open") == "open":
                    debts.setdefault((cl["by"], cl["to"]), set()).add((e.id, i))
                elif comes_on and cl.get("kind") == "come" and cl.get("state", "open") == "open":  # aim_comes
                    comes.setdefault((cl["by"], cl["to"]), set()).add((e.id, i))
        elif on and e.kind in ("kept", "breach", "mended"):
            if e.kind == "mended":
                b = _e154_event(events, d.get("breach"), e.id)
                if b is not None:
                    debts.get((b.actor, b.data.get("to")), set()).discard(b.id)
                    closer[(b.actor, b.data.get("to"))] = e.id
            else:
                con_w = _e154_event(events, d.get("contract"), e.id)
                cls_w = con_w.data.get("clauses") or [] if con_w is not None else []
                if type(d.get("clause")) is int and 0 <= d["clause"] < len(cls_w):
                    cl = cls_w[d["clause"]]
                    debts.get((cl["by"], cl["to"]), set()).discard((d["contract"], d["clause"]))
                    if comes_on and cl.get("kind") == "come":  # aim_comes: a promise to come is over, kept or broken
                        comes.get((cl["by"], cl["to"]), set()).discard((d["contract"], d["clause"]))
                        come_closer[(cl["by"], cl["to"])] = e.id
                    if comes_on and e.kind == "breach":  # aim_comes: a meeting's other half, still open, fell away with
                        # it (void, no event of its own; kept alone, its `kept` follows): this breach ended it
                        for j, x in enumerate(cls_w):
                            if x.get("mine") and x.get("kind") == "come" and (d["contract"], j) in comes.get((x["by"], x["to"]), ()):
                                comes[(x["by"], x["to"])].discard((d["contract"], j))
                                come_closer[(x["by"], x["to"])] = e.id
                    if e.kind == "kept" and cl.get("kind") != "work":
                        closer[(cl["by"], cl["to"])] = e.id
                    elif e.kind == "breach" and d.get("owed"):  # a word of goods broken stands as a debt until made good
                        debts.setdefault((e.actor, d.get("to")), set()).add(e.id)
                    pv = d.get("pay_void")
                    if e.kind == "breach" and type(pv) is int and 0 <= pv < len(cls_w):
                        x = cls_w[pv]
                        if (d["contract"], pv) in debts.get((x["by"], x["to"]), ()):
                            debts[(x["by"], x["to"])].discard((d["contract"], pv))
                            closer[(x["by"], x["to"])] = e.id
        if e.kind == "resolved":  # Phase 4 step 1: a promise put to it is decided, and wakes it no more
            c["decided"].update(x for x in e.parents if type(x) is int and 0 <= x < e.id and events[x].kind == "deciding")
        elif e.kind in ("kept", "breach"):
            c["ended"].add((d.get("contract"), d.get("clause")))
        if e.kind == "mind_dawn":
            bad = "a dawn call"
        elif e.kind == "mind_turn" and named(a):
            p = _e154_event(events, e.parents[0], e.id) if len(e.parents) == 1 else None
            if not (p is not None and (p.kind == "trigger" and p.actor == a and p.data["when"] in ("tension", "want", "aim", "step")
                                       or p.kind == "spoke" and p.data["to"] == a
                                       or p.kind == "mind_turn" and p.actor == a)):
                bad = "an own turn with no cause it holds"
        elif e.kind == "trigger":
            w, key, who, cid = d["when"], d.get("key"), d.get("who"), d.get("cites")
            t = agents[a]["traits"]
            if w == "step":
                ok = bool(c["steps"])
            elif w == "aim":
                aim = held.get(who)
                ok = aim is not None and cid == aim["event"] and e.parents == [cid] and key == f"aim:{who}" \
                    and d["pressure"] == 500 + t["conscientiousness"] // 4 and d["do"] == aim["do"] \
                    and e.tick - max(c["raised"].get((a, key), -cfg["press"]), aim["since"]) >= cfg["press"] \
                    and ("on" not in aim or open_side(a, who, aim["on"], e.id))  # aim_on: never on a clear side
            elif w == "want" and d.get("kind") == "reconnect":
                ok = proactive and named(a) and _reconnect_ok(e, events, c)
            elif w == "want" and d.get("kind") in IMPULSES:
                src = [x for x in events[cid + 1:e.id] if x.kind == "life" and x.actor == a and x.parents == [cid]
                       and x.data.get("feel") == "mood" and x.data.get("why") == d["kind"] and x.data.get("who") == who] \
                    if isinstance(cid, int) and 0 <= cid < e.id else []
                ok = isinstance(who, int) and who != a and e.parents == [cid] and key == f"{d['kind']}:{who}" \
                    and bool(src) and (a, d["kind"], cid) not in c["taken"]
                c["taken"].add((a, d["kind"], cid))
            elif w == "want" and d.get("kind") == "person":  # once a person a day (Sim._notice's noticed)
                day = e.tick // TICKS_PER_DAY
                ok = isinstance(who, int) and who != a and key == f"person:{who}" \
                    and e.parents == ([cid] if cid is not None else []) and (a, who, day) not in c["taken"]
                c["taken"].add((a, who, day))
            elif w == "want" and d.get("kind") in WANT_NEEDS:
                wt, nw = agents[a]["need_weights"], d.get("need")
                need, weight, line = {"hungry": ("hungry", wt["hunger"], 550 + agents[a]["cognition"]["deliberation_threshold"] // 3),
                                      "hungry_coin": ("hungry", wt["hunger"], 550 + agents[a]["cognition"]["deliberation_threshold"] // 3),
                                      "tired": ("tired", wt["rest"], 800 - wt["rest"]),
                                      "lonely": ("lonely", wt["belonging"], 600 - t["extraversion"] // 3 - wt["belonging"] // 2)}[d["kind"]]
                ok = who is None and key == need and isinstance(nw, int) and nw >= line \
                    and d["pressure"] == nw // 2 + weight and e.parents == ([cid] if cid is not None else []) \
                    and e.tick - c["raised"].get((a, key), -cfg["press"]) >= cfg["press"]
            elif w == "want" and d.get("kind") == KIN:  # an adult of its family hungry with no food (Living._want)
                wt, nw, fam = agents[a]["need_weights"], d.get("need"), sim.state["families"][agents[a]["family"]]
                ok = isinstance(who, int) and who != a and who in fam["members"] \
                    and agents[who]["role"] not in ("child", "elder") and key == f"{KIN}:{who}" and isinstance(nw, int) \
                    and nw >= kin_line(wt) and d["pressure"] == nw // 2 + wt["kin_care"] and e.parents == [] \
                    and cid is None and e.tick - c["raised"].get((a, key), -cfg["press"]) >= cfg["press"]
            elif w == "want" and d.get("kind") == PROMISE:  # Phase 4 step 1: a promise of its own put to it
                ask = events[cid] if isinstance(cid, int) and 0 <= cid < e.id else None  # (Contracts._keep_decide)
                ok = ask is not None and ask.kind == "deciding" and ask.actor == a and who == ask.data["to"] \
                    and key == f"{PROMISE}:{ask.data['contract']}:{ask.data['clause']}" and e.parents == [cid] \
                    and d["pressure"] == PROMISE_PRESSURE and cid not in c["decided"] and e.tick < ask.data["until"] \
                    and (ask.data["contract"], ask.data["clause"]) not in c["ended"] \
                    and e.tick - c["raised"].get((a, key), -cfg["press"]) >= cfg["press"]
            elif w == "want" and d.get("kind") == SICK_KIN:
                wt, fam = agents[a]["need_weights"], sim.state["families"][agents[a]["family"]]
                ok = isinstance(who, int) and who != a and who in fam["members"] \
                    and agents[a]["role"] not in ("child", "elder") and key == f"{SICK_KIN}:{who}" \
                    and cid is not None and cid == c["ill_src"].get(who) and e.parents == [cid] \
                    and d["pressure"] == 550 + wt["kin_care"] \
                    and e.tick - c["raised"].get((a, key), -cfg["press"]) >= cfg["press"]
            elif w == "want" and d.get("kind") == LACK_GOOD:
                wt = agents[a]["need_weights"]
                good = (key or "").partition(":")[2]
                items = (sim.state.get("stakes", {}).get("goods") or {}).get("items", {})
                role = agents[a]["role"]
                wear = (sim.state.get("stakes", {}).get("goods") or {}).get("wear") or {}
                takes_good = any(wear[m]["takes"].get(good, 0) > 0 for m in wear if items.get(m, {}).get("maker") == role)
                uses_good = good in items and ((items[good]["use"] == "work" and role in items[good]["users"]
                                                and items[good]["maker"] != role) or takes_good)
                ok = who is None and key == f"{LACK_GOOD}:{good}" and uses_good \
                    and role not in ("child", "elder") and e.parents == [] and cid is None \
                    and d["pressure"] == 450 + wt["wealth"] \
                    and e.tick - c["raised"].get((a, key), -cfg["press"]) >= cfg["press"]
            elif w == "tension":
                kind = (key or "").partition(":")[0]
                ok = d.get("pressure") == 600 + ((1000 - t["agreeableness"]) if kind == "owed" else t["conscientiousness"]) // 4
            else:
                ok = False  # a moment it set itself, or the clock's
            if not ok:
                bad = f"a {w} trigger {d} the log doesn't give"
            if w in ("aim", "tension") or w == "want" and d.get("kind") in WANT_NEEDS + (KIN, PROMISE, SICK_KIN, LACK_GOOD):
                c["raised"][(a, key)] = e.tick
        elif e.kind == "life" and "aim" in d:
            x, p = d["aim"], _e154_event(events, e.parents[0], e.id) if len(e.parents) == 1 else None
            ok = author(p, e, x) and isinstance(x.get("who"), int) \
                and x["who"] != a and 0 <= x["who"] < len(agents) and isinstance(x.get("do"), str) and x["do"] \
                and len(x["do"]) <= AIM_CHARS and " ".join(x["do"].split()) == x["do"] and not AIM_END.match(x["do"]) \
                and x.get("since") == e.tick and x["who"] not in held and (set(x) == {"who", "do", "since"} or (
                    on and set(x) == {"who", "do", "since", "on"} and (
                        x["on"] in (MINE, THEIRS) + (COME_SIDES if comes_on else ()) or trades_on and trade_side(x["on"]))
                    and open_side(a, x["who"], x["on"], e.id)))  # aim_on: a side the log holds, as the reply lands
            if not ok:
                bad = f"an intention {x} no turn of its own set"
            held[x.get("who")] = {"who": x.get("who"), "do": x.get("do"), "since": x.get("since"),
                                  **({"on": x["on"]} if "on" in x else {}), "event": e.id}
        elif e.kind == "life" and "aim_end" in d:
            x = d["aim_end"]
            aim, why = held.get(x.get("who")), x.get("why")
            p = _e154_event(events, e.parents[0], e.id) if len(e.parents) == 1 else None
            turn = author(p, e, x)
            nxt = events[e.id + 1] if e.id + 1 < len(events) else None
            ok = aim is not None and x.get("set") == aim["event"] and why in AIM_ENDS and (
                why in ("done", "dropped") and turn
                or why == "changed" and turn and nxt is not None and nxt.kind == "life" and nxt.actor == a
                and nxt.parents == e.parents and (nxt.data.get("aim") or {}).get("who") == x["who"]
                or why == "crowded" and turn and len(held) == cfg["waits"] + 1
                and aim["event"] == min(v["event"] for v in held.values())
                or why == "lapsed" and e.parents == [aim["event"]] and e.tick - aim["since"] > cfg["keep"] * TICKS_PER_DAY
                or why == "settled" and on and "on" in aim and x.get("on") == aim["on"] and (
                    e.parents == [moved.get(aim["event"])] if trade_side(aim["on"]) is not None  # aim_trade: its good moved
                    else not side(a, x["who"], aim["on"]) and e.parents == [closed(aim["on"], a, x["who"])]
                    and closed(aim["on"], a, x["who"]) > aim["event"]))
            if not ok:
                bad = f"an intention ended {x} as the log doesn't give" + (
                    " (its side cleared with no kept, mended or breach to cite: a ledger fault)" if why == "settled"
                    and aim and "on" in aim and trade_side(aim["on"]) is None
                    and closed(aim["on"], a, x.get("who")) < aim["event"] else "")
            held.pop(x.get("who"), None)
        elif e.kind == "wake" and named(a) and not d.get("free"):  # (a body a player holds free wakes unwatched)
            stale = [v for v in held.values() if e.tick - v["since"] > cfg["keep"] * TICKS_PER_DAY]
            if stale:
                bad = f"intentions held past keep at a wake: {stale}"
        if trades_on:
            trade_moved(e)
        if bad and rep:
            out.append(f"event {e.id}: {bad}")
    c["n"] = len(events)
    if c["steps"]:
        out.extend(c["steps"].unfinished(sim))
    for ag in agents:
        lf = ag.get("life") or {}
        if not named(ag["id"]) or "aims" not in lf:
            continue
        want = sorted(c["aims"].get(ag["id"], {}).values(), key=lambda v: v["event"])
        raised = {k: v for (x, k), v in c["raised"].items() if x == ag["id"]}
        if lf["aims"] != want or len(lf["aims"]) > cfg["waits"]:
            out.append(f"agent {ag['id']}: its intentions are not what the log gives")
        if on and any("on" in x and trade_side(x["on"]) is None and not side(ag["id"], x["who"], x["on"])
                      for x in lf["aims"]):
            out.append(f"agent {ag['id']}: an intention held on a side of the ledger the log has clear")
        late = [x for x in lf["aims"] if trades_on and trade_side(x.get("on")) is not None and x.get("event") in moved
                and events[moved[x["event"]]].tick < sim.state["tick"] - 1]  # aim_trade: its scan saw that move by now
        if late:
            out.append(f"agent {ag['id']}: a trade intention whose good moved is still held: {late}")
        if proactive:
            aid = ag["id"]
            available = {str(y): eid for y, eid in c["contact"].get(aid, {}).items() if eid not in c["used"]}
            if lf.get("reconnectable") != available or lf.get("reconnect_day") != c["day"].get(aid, -1):
                out.append(f"agent {aid}: direct exchanges or reconnect cooldowns differ from the log")
        if lf["raised"] != raised:
            out.append(f"agent {ag['id']}: what woke it (raised) is not what the log gives")
    return out


def opening_food_price(pop: dict) -> int:
    """The food price in force before the stall's first `price` step, as Sim.__init__ sets it from genesis alone: the
    year's price for the opening stock (OPENING_FOOD) against a day of the village's meals (Economy._price_now), or
    FOOD_PRICE in a world with no year (Economy._price). Only a `price` event moves it after that (Economy._reprice)."""
    stakes = pop.get("stakes") or {}
    return food_price(stakes["year"]["prices"], OPENING_FOOD, market_cap(pop["agents"]) // MARKET_KEEP_DAYS) \
        if "year" in stakes else FOOD_PRICE


def food_price_at(events: list[Event], upto: int) -> int:
    """The food price in force for event `upto` (Economy._price): the last `price` step before it, else the opening
    price (opening_food_price). A step is emitted at a tick's end, so it is in force for every later event."""
    step = next((p for p in reversed(events[:upto]) if p.kind == "price"), None)  # (review of round 11: a step to 0
    return opening_food_price(events[0].data["population"]) if step is None else step.data.get("price")  # is in force)


class MealLedger:
    """Follow the price, stock and each purse up to the decision, including earlier acts in the same tick."""

    def __init__(self, pop: dict):
        agents, stakes = pop["agents"], pop["stakes"]
        pct = stakes.get("goods", {}).get("coin_pct", 100)
        self.lines = [550 + a["cognition"]["deliberation_threshold"] // 3 for a in agents]
        self.coin = [a["start"]["coin"] * pct // 100 for a in agents]
        self.stock = OPENING_FOOD
        self.year = "year" in stakes
        self.price = opening_food_price(pop)

    def see(self, e: Event, events: list[Event]):
        k, a, d = e.kind, e.actor, e.data
        if k == "price":
            self.price = d["price"]
        elif k == "sell":
            self.stock += d["food"]
            self.coin[a] += d["food"] * (self.price - 1 if self.year else FARMER_SELL_PRICE)
        elif k in ("spoil", "blight"):
            self.stock -= d["market_food_lost"]
        elif k == "store_in":  # Engine 157 K1: the granary buys what would rot off the stall, with the chest's coin
            self.stock -= d.get("food", 0)  # (Engine 158 F-C: a shelf buy of wood or remedies takes no food)
        elif k == "commission":  # K3: each payee's share of a meal sold
            for i, share in d["to"]:
                self.coin[i] += share
        elif k == "chest_gift":  # the key civic's gift: coin from the giver into the chest
            self.coin[a] -= d.get("coin", 0)
        elif k in ("produce", "sell_good", "alms"):  # (a watch wage from the chest is a produce of coin)
            self.coin[a] += d.get("coin", 0)
        elif k == "tithe":
            self.coin[a] -= d["coin"]
        elif k == "purse":
            self.coin[d["from"]] -= d["coin"]
            self.coin[a] += d["coin"]
        elif k == "receipt" and d["ok"] and d["action"] != "sell_food":  # (Engine 157 P1-4: a held body's sale
            # of food is its `sell`, read above; its receipt's `coin` is no coin handed anyone)
            if d["action"] == "buy_food":
                self.stock -= d["food"]
                self.coin[a] -= d["food"] * self.price
            elif d["action"] in STALL_SELLS:
                self.coin[a] += d["coin"]
            elif d["action"] in STALL_BUYS:
                self.coin[a] -= d["coin"]
            elif d["action"] == "buy_from" or "coin" in d:
                n = self.price if d["action"] == "buy_from" else d["coin"]
                self.coin[a] -= n
                self.coin[d["to"]] += n
        elif k == "deal" and d["ok"]:
            n = d.get("gives", {}).get("coin", 0) - d.get("gets", {}).get("coin", 0) - d.get("coin", 0)
            self.coin[d["from"]] -= n
            self.coin[d["to"]] += n
        elif k in ("kept", "mended"):
            n = _moved(events, d).get("coin", 0)
            self.coin[a] -= n
            self.coin[d["to"]] += n

    def hungry(self, e: Event, cl: dict) -> bool:
        d = e.data
        return cl["what"].get("food", 0) > 0 and all(type(d.get(k)) is int and d[k] >= 0
                                                    for k in ("hunger", "food", "coin", "price", "stall")) \
            and d["food"] == 0 and self.lines[e.actor] <= d["hunger"] <= 1000 \
            and (d["coin"], d["price"], d["stall"]) == (self.coin[e.actor], self.price, self.stock) \
            and (d["coin"] < d["price"] or d["stall"] == 0)


def _recipient_resolved_fault(events: list[Event], e: Event, met: set) -> str | None:
    """Engine 157 (Steering S1(b); Contracts._meet_due, _meet_cause): in a world where causes decide, whether the one a
    confirmed hand or come at a place and an hour is owed to means to be there is its rule's, once a clause: a
    `resolved` "as" "recipient" by the one owed (`to` the one who owes), citing the contract and then its cause's
    events, kept apart from the decision of the one who owes (which has its own `resolved`). Its cause is "word" (it
    goes, nothing cited), "clash" (a contract in which it owes a clause of its own holds it elsewhere at that hour,
    cited and named `with`) or "grudge" (an affinity at or under GRUDGE, citing at most the change behind it); it goes
    only for "word"."""
    d = e.data
    key, cause = (d.get("contract"), d.get("clause")), d.get("cause")
    con = _e154_event(events, key[0], e.id)
    cls = (con.data.get("clauses") or []) if con is not None and con.kind == "contract" else []
    cl = cls[key[1]] if type(key[1]) is int and 0 <= key[1] < len(cls) else None
    rest = e.parents[1:]
    ok = cl is not None and "confirmed" in con.data and cl["to"] == e.actor and cl["by"] == d.get("to") \
        and cl["kind"] in ("hand", "come") and "place" in cl and "at" in cl and not cl.get("mine") \
        and key not in met and e.origin == "rule" and e.parents[:1] == [key[0]] \
        and cause in ("word", "clash", "grudge") and d.get("keeps") == int(cause not in LETS_GO) \
        and set(d) == {"contract", "clause", "to", "as", "keeps", "cause"} | ({"with"} if cause == "clash" else
                                                                             {"affinity"} if cause == "grudge" else set())
    if ok and cause == "word":
        ok = rest == []
    elif ok and cause == "clash":
        mine = _e154_event(events, rest[0], e.id) if len(rest) == 1 else None
        ok = mine is not None and mine.kind == "contract" and d["with"] == mine.id \
            and any(x.get("by") == e.actor for x in mine.data.get("clauses") or [])
    elif ok:
        ok = len(rest) <= 1 and type(d["affinity"]) is int and d["affinity"] <= GRUDGE
    met.add(key)
    return None if ok else f"the one owed a meeting decided as the log doesn't give: {d}"


def cause_violations(events: list[Event], start: int = 0, carry: dict | None = None) -> list[str]:
    """Phase 4 step 1 (Steering 2026-12-11 13:49Z, plan/three-cores-steering.md; contracts key `cause`): whether a
    villager keeps a promise comes from a cause, never by chance. From the log alone: in such a world no `weighed` (the
    keep roll) and no mend roll; a `deciding` puts a clause to the villager that owes it, once, before its `until`; a
    `resolved` decides a clause once, of the one who owes it, its cause one of RESOLVED: "chose" is its own turn's
    (it cites the clause's `deciding` and then one `mind_turn` of its own that came after it, in that order, and keeps
    either way), any other is its rule's (it keeps only for "word"; a clause put to it is decided by rule only from
    its `until` on, citing the `deciding`; "clash" cites an earlier contract, "grudge" holds an affinity at or under
    GRUDGE); and a `breach` "wouldn't" follows a `resolved` that let it go, citing it and carrying its cause, but for
    a player's own no-show (its half of a meeting, or its own word while it holds the body), which is the engine's
    verdict on the player and carries no decision. A possess takes a decision about the player's own word back
    (Contracts._own_word_back): from then that clause may be put to the body and decided once more. It holds a rule's
    cause to its kind, cites and held values. Hunger requires no food and no affordable meal on the stall, checked
    against the ledger. A breach by rule records the exact note its actor should receive (cause_note_violations).
    A world without the key has neither decision event. Read from the log's start (or where `carry` left off).
    Only events from `start` on are reported."""
    out = []
    c = carry if carry is not None else {}
    if not c and events:
        c.update(n=0, asked={}, decided={}, held=None,  # (contract, clause) -> the deciding / the resolved event;
                 # the body a player holds (a player's own no-show is the engine's verdict, never a villager's choice)
                 on=bool(((events[0].data.get("population") or {}).get("stakes") or {}).get("contracts", {}).get("cause")))
        if c["on"]:
            pop = events[0].data["population"]
            c.update(meals=MealLedger(pop), due={}, paid={},
                     people=[{"name": a["name"], "home": pop["families"][a["family"]]["home"]} for a in pop["agents"]])
    if not events:
        return out
    on, asked, decided = c["on"], c["asked"], c["decided"]

    def own(key, body):  # a player's own word: owed by the body that made the offer, not a villager's proposal
        con = events[key[0]] if isinstance(key[0], int) and 0 <= key[0] < len(events) else None
        cls = con.data.get("clauses") or [] if con is not None and con.kind == "contract" else []
        cl = cls[key[1]] if isinstance(key[1], int) and 0 <= key[1] < len(cls) else None
        return (cl is not None and cl["by"] == body == con.actor and not con.data.get("proposed")
                and "declared" not in con.data)
    for e in events[c["n"]:]:
        d, rep = e.data, e.id >= start
        bad = None
        if on:
            c["meals"].see(e, events)
            if e.kind == "missed" and d.get("due") is not None:
                c["due"][d["contract"], d["clause"]] = d["due"]
            if e.kind == "receipt" and "toward" in d:
                c["paid"].setdefault(tuple(d["toward"]), []).append(e.id)
        if e.kind in ("possess", "release"):
            c["held"] = d.get("agent") if e.kind == "possess" else None
        if e.kind == "possess" and on:  # its own word comes back with the body (Contracts._own_word_back): a decision
            for key in [k for k in decided if own(k, d.get("agent"))]:  # made while it was let go falls away, and
                del decided[key]  # let go again, the body may be asked and decide afresh
                asked.pop(key, None)
        if e.kind in ("deciding", "resolved") and not on:
            bad = f"a {e.kind} without the key cause"
        elif e.kind == "weighed" and on:
            bad = "a keep roll in a world where causes decide"
        elif e.kind == "resolved" and d.get("as") == "recipient":
            bad = _recipient_resolved_fault(events, e, c.setdefault("met", set()))
        elif e.kind == "breach" and on and "mend_roll" in d:
            bad = "a mend roll in a world where causes decide"
        elif e.kind == "deciding":
            con = _e154_event(events, d.get("contract"), e.id)
            cl = (con.data.get("clauses") or [])[d["clause"]] if con is not None and con.kind == "contract" \
                and type(d.get("clause")) is int and 0 <= d["clause"] < len(con.data.get("clauses") or []) else None
            if cl is None or cl["by"] != e.actor or cl["to"] != d["to"] or e.parents != [d["contract"]] \
                    or (d["contract"], d["clause"]) in asked or not e.tick < d["until"]:
                bad = f"a promise put to {e.actor} as the log doesn't give: {d}"
            asked[(d["contract"], d["clause"])] = e
        elif e.kind == "resolved":
            key, cause, keeps = (d.get("contract"), d.get("clause")), d.get("cause"), d.get("keeps")
            con = _e154_event(events, key[0], e.id)
            cl = (con.data.get("clauses") or [])[key[1]] if con is not None and con.kind == "contract" \
                and type(key[1]) is int and 0 <= key[1] < len(con.data.get("clauses") or []) else None
            ask = asked.get(key)
            rest = e.parents[1 + (ask is not None):]
            ok = cl is not None and cl["by"] == e.actor and cl["to"] == d.get("to") and key not in decided \
                and cause in RESOLVED and keeps in (0, 1) and e.parents[:1] == [key[0]] \
                and (ask is None or e.parents[1:2] == [ask.id])
            if ok and cause == "chose":
                turn = _e154_event(events, rest[0], e.id) if len(rest) == 1 else None
                ok = ask is not None and turn is not None and turn.kind == "mind_turn" and turn.actor == e.actor \
                    and turn.id > ask.id
            elif ok:
                ok = keeps == int(cause not in LETS_GO) and (ask is None or e.tick >= ask.data["until"]) \
                    and (rest == [] if cause in ("word", "hungry") else
                         len(rest) == 1 and type(rest[0]) is int and 0 <= rest[0] < key[0] and d.get("with") == rest[0]
                         and events[rest[0]].kind == "contract" if cause == "clash"
                         else len(rest) <= 1) \
                    and (cause != "grudge" or isinstance(d.get("affinity"), int) and d["affinity"] <= GRUDGE) \
                    and (cause != "hungry" or c["meals"].hungry(e, cl))
            if not ok:
                bad = f"a promise decided as the log doesn't give: {d}"
            decided[key] = e
        elif e.kind == "breach" and "actor_note" in d and not (
                on and d.get("why") == "wouldn't" and d.get("cause") in LETS_GO):
            bad = "an actor note without a rule letting the promise go"
        elif e.kind == "breach" and on and d.get("why") == "wouldn't":
            key = (d.get("contract"), d.get("clause"))
            con = _e154_event(events, key[0], e.id)
            cl = (con.data.get("clauses") or [])[key[1]] if con is not None and con.kind == "contract" \
                and type(key[1]) is int and 0 <= key[1] < len(con.data.get("clauses") or []) else None
            # a player's half of a meeting (plans-2a) or a player's own word (Contracts._own_word): its no-show is the
            # engine's verdict on the player, and no villager decided it
            players = cl is not None and (bool(cl.get("mine")) or cl["by"] == c["held"] == con.actor
                                          and not con.data.get("proposed") and "declared" not in con.data)
            r = decided.get(key)
            if players:
                if r is not None or "cause" in d:
                    bad = "a player's no-show carries a villager's decision"
            elif cl is None or r is None or r.data["keeps"] != 0 or r.id not in e.parents or d.get("cause") != r.data["cause"] \
                    or e.actor != cl["by"] or d.get("to") != cl["to"]:
                bad = "a word broken by choice that no decision let go"
            elif r.data["cause"] in LETS_GO:
                # Rebuild the word as it stood at breach, including a postponed hour or a partial payment.
                due = c["due"].get(key, cl["due"])
                now = {**cl, "due": due}
                if "at" in cl:
                    now["at"] += due - cl["due"]
                left = _moved(events, {"gives": cl["what"], "payments": c["paid"][key]}) if key in c["paid"] else cl["what"]
                who = c["people"][cl["to"]]["name"]
                note = breach_note(who, plan_x(now, e.tick, agents=c["people"]), cl["what"], left, r.data["cause"])
                if d.get("actor_note") != note:
                    bad = "missing or wrong actor note for the cause of a broken promise"
        if bad and rep:
            out.append(f"event {e.id}: {bad}")
    c["n"] = len(events)
    return out


def cause_note_violations(sim: Sim, start: int = 0) -> list[str]:
    """Check delivery to the actor, including a note folded by sleep in the breach tick. Older episodes can fade."""
    from .own_acts import stamp
    out = []
    for e in sim.events[start:]:
        if e.kind != "breach" or "actor_note" not in e.data:
            continue
        a = sim.state["agents"][e.actor]
        line = f"{stamp(e.tick)} {e.data['actor_note']}"
        if e.tick > a["slept_at"]:
            found = (e.tick, line.split(" ", 2)[2]) in zip(a["recent_ticks"], a["recent"])
        else:
            if len(a["episodes"]) >= 80 - a["cognition"]["forgetting"] // 20:
                continue  # the fold can discard this note
            found = any(x["tick"] == e.tick and x["text"] == line for x in a["episodes"])
        if not found:
            out.append(f"event {e.id}: actor {e.actor} missing the note for a broken promise")
    return out


def acts_violations(events: list[Event], start: int = 0, carry: dict | None = None) -> list[str]:
    """Phase 4 step 2, the mind's half (talk key `acts`; plan/phase4-reading-fields.md §6): a decision on the player's
    ask or deal is the listener's mind's, made from the ledger's typed record of the act. From the log alone: a
    `mind_decide` that carries a record (`act`) is in a world with the key, under a key of LINE_ATTEMPTS (a line's) or
    OFFER_ATTEMPTS (a keyed offer's); its record is the one the engine fills from the terms it decides (acts.from_move
    of its move and price; acts.from_offer of its sides), and it cites what filled it: the `said` line its `with` said
    to it, or the `offered` offer its `with` put to it with those sides. In such a world a line's ask or sale that the
    record holds is never rolled nor decided without its record (contract-2's T1 is rolled, as before), and a keyed
    offer the record holds is rolled only where its tick had already put OFFER_ATTEMPTS offers to that receiver. A
    world without the key has no record on any decision. Read from the log's start (or where `carry` left off);
    events from `start` on are reported."""
    out = []
    c = carry if carry is not None else {}
    if not c and events:
        talk = ((events[0].data.get("population") or {}).get("stakes") or {}).get("talk", {})
        c.update(on=bool(talk.get("acts")), unified=bool(talk.get("acts") and talk.get("sayback")), offers={})  # (receiver, tick) -> the offers its mind was asked to decide
    if not events:
        return out
    for e in events[c.setdefault("n", 0):]:
        c["n"] = e.id + 1
        d, bad = e.data, None
        if e.kind == "mind_decide" and "act" in d:
            src = _e154_event(events, e.parents[0], e.id) if e.parents else None
            if not c["on"]:
                bad = "a decision on an act's record in a world without the key"
            elif d.get("move") == "asks_later":
                if not _tw_decision(events, e):
                    bad = "a delivery decision without its interpreted request"
            elif d.get("move") == "offer":
                filed = c["offers"].setdefault((e.actor, d.get("filed", e.tick)), [])
                filed.append(e.id)
                if d.get("attempt") not in OFFER_ATTEMPTS or d["act"] != from_offer(d.get("gives"), d.get("gets")) \
                        or src is None or src.kind != "offered" or src.actor != d.get("with") \
                        or src.data.get("with") != e.actor or "later" in src.data \
                        or from_offer(src.data.get("gives"), src.data.get("gets")) != d["act"]:
                    bad = "an offer's decision that isn't its terms' record, from the offer"
            elif d.get("move") == DEAL_MOVE:
                src2 = events[e.parents[1]] if len(e.parents) == 2 and type(e.parents[1]) is int and 0 <= e.parents[1] < e.id else None
                if (d.get("attempt") not in LINE_ATTEMPTS or len(e.parents) != 2 or src is None or src.kind != "said"
                        or "move" in src.data or src.actor != d.get("with") or src.data.get("with") != e.actor
                        or src2 is None or src2.kind != "mind_interpret" or src2.parents != [src.id]
                        or src2.actor != e.actor or src2.tick != src.tick or src2.data.get("act") != d["act"]
                        or _e156_sides(d["act"], src, d.get("gives")) != (d.get("gives"), d.get("gets"))):
                    bad = "a dialogue deal decision without its interpreted act"
            elif d.get("attempt") not in LINE_ATTEMPTS or not (
                    d["act"] == from_move(d.get("move"), d.get("price"))
                    or src is not None and "move" not in src.data and _declared_move(
                        events, d["act"], from_move(d.get("move"), d.get("price")))) \
                    or src is None or src.kind != "said" or src.actor != d.get("with") \
                    or src.data.get("with") != e.actor or "t1" in d:
                bad = "a line's decision that isn't its move's record, from the line"
            elif c["unified"] and "move" not in src.data and not _interpreted_move(events, e, d):
                bad = "a decision without its interpreted act"
        elif c["on"] and e.kind == "mind_decide" and (
                d.get("move") in ("asks_later", DEAL_MOVE) or from_move(d.get("move"), d.get("price")) is not None):
            bad = "a decision on a line's act without its record"
        elif c["on"] and e.kind == "decided" and d.get("move") in ("asks_food", BUY_MOVE) and "t1" not in d \
                and from_move(d["move"], d.get("price")) is not None:
            bad = "a roll on a line's act the record holds"
        if bad is not None and e.id >= start:
            out.append(f"event {e.id}: {bad}")
    if c["on"]:  # a keyed offer the record holds is rolled only past OFFER_ATTEMPTS in its tick
        for e in events[start:]:
            if e.kind == "decided" and e.data.get("move") == "offer" and "later" not in e.data \
                    and from_offer(e.data.get("gives"), e.data.get("gets")) is not None \
                    and len(c["offers"].get((e.actor, e.tick), ())) < len(OFFER_ATTEMPTS):
                out.append(f"event {e.id}: a roll on an offer the record holds, with a decision's key free")
    return out


def _aid_gift(events: list[Event], src: Event | None, giver, to: int) -> bool:
    """Engine 157 K2 (Living._aid): whether `src` is a gift from `giver` to `to` that can meet a need: an ok give_food
    receipt ("gave", food handed over), or an ok offer receipt "gave" whose deal handed food or a good used for the
    sick (a remedy)."""
    if src is None or src.kind != "receipt" or src.actor != giver or src.data.get("to") != to \
            or not src.data.get("ok") or src.data.get("why") != "gave":
        return False
    if src.data["action"] == "give_food":
        return type(src.data.get("food")) is int and src.data["food"] > 0
    if src.data["action"] != "offer":
        return False
    deal = _e154_event(events, src.parents[1] if len(src.parents) >= 2 else None, src.id)
    gives = deal.data.get("gives") if deal is not None and deal.kind == "deal" else None
    if not isinstance(gives, dict):
        return False
    rows = ((events[0].data.get("population") or {}).get("stakes") or {}).get("goods", {}).get("items", {})
    return gives.get("food", 0) > 0 or any(gives.get(g, 0) > 0 for g, row in rows.items() if row.get("use") == "sick")


def feel_violations(sim: Sim, start: int = 0, carry: dict | None = None) -> list[str]:
    """living-3 (Steering 2026-12-10 17:58Z, b): what a villager feels is a cache of the log. Re-derived from the
    `life` events that carry `feel`, each held to the ledger event it cites: trust moves only on a kept, mended or
    broken word toward it by the one it is about, by trust_step; mood only on an occasion of MOOD_BY's whys by
    mood_step, or by half toward 0 at a night ("night", citing nothing); familiarity by 1 a pair-day on a line or a
    talk between the two. Every kept (but one kept alone, which is no occasion), mended or broken word toward a
    villager whose feelings are kept moves its trust,
    and every first talk of a pair-day its familiarity. The stored trust, familiarity, mood and causes equal what the
    log gives. Read from the log's start (or from where `carry` left off); events from `start` on are reported."""
    cfg = sim.state.get("stakes", {}).get("living") or {}
    if not cfg.get("feel"):
        return [f"event {e.id}: a feeling moved without the feel row" for e in sim.events[start:]
                if e.kind == "life" and "feel" in e.data]
    events, agents = sim.events, sim.state["agents"]
    named = lambda i: cfg["who"] == "all" or i in cfg["who"]  # noqa: E731
    c = carry if carry is not None else {}
    if not c:
        c.update(n=0, trust={}, known={}, met={}, mood={}, causes={}, owed={}, aided={})
    out = []
    from .sim_base import TICKS_PER_DAY
    standing = sim.state.get("stakes", {}).get("standing")
    for e in events[c["n"]:]:
        d = e.data
        rep = e.id >= start
        if e.kind in TRUST_BY and isinstance(d.get("to"), int) and named(d["to"]) and d["to"] != e.actor \
                and not d.get("alone"):  # plans-1: a word kept alone is no occasion (Contracts._perform); nothing moves
            c["owed"][e.id] = ("trust", d["to"], e.actor)
        if e.kind in FEEL_TALK:
            o = d.get("to", d.get("with"))
            if isinstance(o, int) and o != e.actor:
                for x, y in ((e.actor, o), (o, e.actor)):
                    if named(x) and c["met"].get((x, y)) != e.tick // TICKS_PER_DAY:
                        c["met"][(x, y)] = e.tick // TICKS_PER_DAY
                        c["owed"][("known", e.id, x)] = ("known", x, y)
        if e.kind != "life" or "feel" not in d:
            continue
        a, f, who, by, why = e.actor, d["feel"], d.get("who"), d.get("by"), d.get("why")
        src = _e154_event(events, e.parents[0], e.id) if e.parents else None
        t = agents[a]
        ok = named(a) and isinstance(by, int)
        if ok and f == "trust" and why == "aided":  # Engine 157 K2 (--standing; Living._aid): a gift that met a need
            ok, day = standing is not None and _aid_gift(events, src, who, a), e.tick // TICKS_PER_DAY
            need = d.get("need")
            ok = ok and e.parents == [src.id] and set(d) == {"feel", "who", "by", "why", "need"} and (
                need == "ill" or type(need) is int and standing["aid_need"] <= need <= 1000) \
                and c["aided"].get(a, {}).get(str(who)) != day  # once a giver a day
            if ok:
                old = c["trust"].get((a, who), 0)
                new = max(-FEEL_MAX, min(FEEL_MAX, old + trust_step(t, 1)))  # one kept word's step
                ok, c["trust"][(a, who)] = by == new - old, new
                c["aided"][a] = {k: v for k, v in c["aided"].get(a, {}).items() if v == day} | {str(who): day}
        elif ok and f == "trust":
            ok = (src is not None and e.parents == [src.id] and src.kind in TRUST_BY and src.actor == who
                  and src.data.get("to") == a and why in TRUST_BY_WHY)
            if ok:
                old = c["trust"].get((a, who), 0)
                new = max(-FEEL_MAX, min(FEEL_MAX, old + trust_step(t, TRUST_BY[src.kind])))
                ok, c["trust"][(a, who)] = by == new - old, new
                c["owed"].pop(src.id, None)
        elif ok and f == "mood":
            old = c["mood"].get(a, 0)
            if why == "night":
                new = (abs(old) // 2) * (1 if old > 0 else -1)
                ok = e.parents == [] and who is None and old != 0
            else:
                ok = why in MOOD_BY and src is not None and e.parents == [src.id] and who is not None
                new = max(-FEEL_MAX, min(FEEL_MAX, old + mood_step(t, MOOD_BY[why]))) if ok else old
            ok = ok and by == new - old
            c["mood"][a] = new
        elif ok and f == "known":
            ok = (by == 1 and src is not None and e.parents == [src.id] and src.kind in FEEL_TALK
                  and c["owed"].pop(("known", src.id, a), None) == ("known", a, who))
            if ok:
                c["known"][(a, who)] = c["known"].get((a, who), 0) + 1
        else:
            ok = False
        if ok and who is not None and why in MOOD_BY:
            cs = c["causes"].setdefault((a, who), [])
            if not cs or cs[-1][2] != src.id:
                cs.append([e.tick, why, src.id])
                del cs[:-(HISTORY_CAUSES if cfg.get("persistence") else CAUSES)]
        if not ok and rep:
            out.append(f"event {e.id}: a feeling {f} {d} the ledger doesn't give")
    c["n"] = len(events)
    # a word kept, made good or broken toward it, or a pair-day's first line, that moved nothing (one tick's grace:
    # the move is written in the tick of its event, so anything older than this tick is late)
    now = sim.state["tick"]
    for k, (f, x, y) in list(c["owed"].items()):
        eid = k if f == "trust" else k[1]
        if events[eid].tick < now - 1:
            if eid >= start or carry is not None:
                out.append(f"event {eid}: villager {x}'s {f} toward {y} did not move")
            del c["owed"][k]
    for a in agents:
        lf = a.get("life") or {}
        if not named(a["id"]) or "trust" not in lf:
            continue
        i = a["id"]
        want_t = {str(o): v for (x, o), v in c["trust"].items() if x == i}
        want_k = {str(o): v for (x, o), v in c["known"].items() if x == i}
        want_c = {str(o): [[tk, w, eid] for tk, w, eid in v] for (x, o), v in c["causes"].items() if x == i}
        got_c = {k: [x[:3] for x in v] for k, v in lf["causes"].items()}
        if lf["trust"] != want_t or lf["known"] != want_k or lf["mood"] != c["mood"].get(i, 0) or got_c != want_c \
                or lf.get("aided") != c["aided"].get(i):  # Engine 157 K2: the givers whose aid moved it on its last day of aid
            out.append(f"agent {i}: its feelings are not what the log gives")
    return out


def stride_violations(events: list[Event], start: int = 0, carry: dict | None = None) -> list[str]:
    """stride-1: in a world whose hold stake holds `stride`, every walk that carries `w` (the live runner's clock,
    in milliseconds) went no farther than real time allows, re-derived from the log alone: from each possess the
    body has one second's walking kept, earns `stride` tiles a real second between stamped walks that moved it
    and keeps a second's at most, and each `moved` that cites such a walk spends a tile for a tile (a refused
    walk moves nothing and leaves the clock where it was, as Movement._walk does). A `w` in a world without the
    key, or on anything but a walk, is the log's fault too. What is kept at `start` depends on the walks before
    it, so the log is read from its beginning and events from `start` on are reported; or, with a `carry` (the
    Checker's, updated here), from where the last call left off, and all of that is reported, which takes in the
    walks a live world took between two steps (Sim.take), before the Checker's own window opened."""
    g = events[0] if events else None
    stride = g.data.get("population", {}).get("stakes", {}).get("hold", {}).get("stride", 0) \
        if g is not None and g.kind == "genesis" else 0
    c = carry if carry is not None else {}
    if c:
        start = c["n"]
    else:
        c.update(n=0, then=None, kept=stride * 1000)
    out = []
    for e in events[c["n"]:]:
        if e.kind == "possess":
            c["then"], c["kept"] = None, stride * 1000
        elif e.kind == "act" and e.origin == "player" and "w" in e.data:
            if not stride or e.data.get("action") != "walk":
                if e.id >= start:
                    out.append(f"event {e.id}: a real-time stamp on {e.data.get('action')!r} in a world "
                               f"{'with' if stride else 'without'} stride")
                continue
            m = events[e.id + 1] if e.id + 1 < len(events) else None
            if m is None or m.kind != "moved" or m.parents != [e.id]:
                continue  # refused (asleep, bedtime): nothing moved, nothing spent, the clock stays
            w = e.data["w"]
            kept = min(c["kept"] + stride * max(0, w - (w if c["then"] is None else c["then"])), stride * 1000)
            gone = abs(m.data["pos"][0] - m.data["from"][0]) + abs(m.data["pos"][1] - m.data["from"][1])
            if gone * 1000 > kept and e.id >= start:
                out.append(f"event {m.id}: walked {gone} tiles on {kept / 1000:g} tiles of real time (stride {stride})")
            c["then"], c["kept"] = w, kept - 1000 * gone
    c["n"] = len(events)
    return out


def claim_violations(sim: Sim, a: dict) -> list[str]:
    """relay-1: what a villager holds of claims and tells. No claim, relay or tell errand in a world without the
    stake. Each claim is whole and of a known kind, one per origin, at most the stake's hops out, its quote within
    the cut for its hop (a relayed one: the first cut), its sentence the engine's for its hop, about who it says,
    and its cause an event of the log no later than it was got. At most `keep` are held, but for those open tells
    hold. An open tell names someone else, was opened by a `tell` event of its holder's that names its errand day,
    and its claim is held; a tell errand is the errand of one whose day has come. A tell that ended (R12) is kept
    once per claim and person, says `told` or `lapsed`, is of a claim still held, and is not also open. relay-1b
    (F-e): at most the stake's `open` tells are open for one player, and no day holds more than `a_day` of them.
    relay-2b: its day's share of lines said aloud is within the voice stake's, and held only with it."""
    rl, aid, n = sim.state.get("stakes", {}).get("relay"), a["id"], len(sim.state["agents"])
    cs, rs = a.get("claims", []), a.get("relays", [])
    if rl is None:
        return [f"agent {aid} holds claims or tells without the stake"] if (
            "claims" in a or "relays" in a or "relayed" in a or "tell_day" in a or "voiced" in a or "comes" in a
            or "drawn" in a
            or (a["override"] or {}).get("do") == "tell") else []
    out, names = [], [o["name"] for o in sim.state["agents"]]
    vc, today = rl.get("voice"), sim.state["tick"] // TICKS_PER_DAY
    said = a.get("voiced")
    if said is not None and not (vc is not None and set(said) == {"day", "n"} and type(said["day"]) is int
                                 and said["day"] <= today and type(said["n"]) is int and 1 <= said["n"] <= vc["a_day"]):
        out.append(f"agent {aid} lines said aloud {said}")
    for c in cs:
        last = rl["hearsay"]["hops"] if "hearsay" in rl else len(rl["quote"]) - 1  # relay-4
        ok = (set(c) - {"relay", "hearsay"} == CLAIM_KEYS and c["k"] in WORDS
              and 0 <= c["hops"] <= last + bool(c.get("relay"))
              and bool(c.get("hearsay")) == (c["hops"] >= len(rl["quote"]) and not c.get("relay"))
              and c.get("hearsay", 1) == 1 and (not c.get("hearsay") or c["k"] == "said" or c["quote"] == "")
              and all(type(c[k]) is int and 0 <= c[k] < n for k in ("by", "to", "from")) and c["about"][:1] == [c["by"]]
              and len(set(c["about"])) == len(c["about"]) and all(type(i) is int and 0 <= i < n for i in c["about"])
              and 0 <= c["origin"] <= c["id"] < len(sim.events) and sim.events[c["id"]].tick == c["tick"]
              and (c["hops"] == 0) == (c["origin"] == c["id"]) and (c["hops"] == 0) == (c["from"] == c["by"])
              and (c["to"] == aid) == (c["hops"] == 0) and c["by"] != aid
              and len(c["quote"].removesuffix(CUT)) <= rl["quote"][0 if c.get("relay") else min(c["hops"], len(rl["quote"]) - 1)]
              and c["what"] == words(c["k"], c["x"], names[c["by"]], names[c["to"]], c["hops"])
              and c.get("relay", 1) == 1)
        if not ok:
            out.append(f"agent {aid} claim {c}")
        elif c["k"] == "trade_refused" and _SP.ASKS_LAPSE:  # Engine 156 (P0-4): a no the player said to the asker
            r = sim.events[c["origin"]]
            cause = sim.events[r.parents[2]] if r.kind == "receipt" and len(r.parents) >= 3 \
                and type(r.parents[2]) is int and 0 <= r.parents[2] < r.id else None
            if not (r.kind == "receipt" and r.data.get("action") == "trade" and r.data.get("why") == "refused"
                    and cause is not None and _ST.told_no(cause, r.actor)):
                out.append(f"agent {aid} claim {c}: a trade refused that no act or answer of the player's aimed at"
                           f" {r.actor} refused")
        elif c["k"] == "worked_for":  # Engine 157 (P1-1): the work the one it was for learned of (Work._worked_for_told)
            r = sim.events[c["origin"]]
            if not (r.kind == "produce" and r.actor == c["by"] and r.data.get("for") == c["to"]):
                out.append(f"agent {aid} claim {c}: work for {c['to']} that no produce of {c['by']}'s was for them")
        elif c["k"] == "gave_chest":  # Engine 157: a gift to the village seen beside the giver (Player._do_give_chest)
            r = sim.events[c["origin"]]
            what = "food" if "food" in r.data else "coin"
            if not (r.kind == "chest_gift" and r.actor == c["by"] and c["x"] == f"{r.data.get(what)} {what}"):
                out.append(f"agent {aid} claim {c}: a gift to the village that no chest_gift of {c['by']}'s gave")
    if len({c["origin"] for c in cs}) != len(cs):
        out.append(f"agent {aid} holds two claims of one origin")
    held = {r["origin"] for r in rs}
    if len(cs) > max(rl["keep"], len(held) + 1):
        out.append(f"agent {aid} holds {len(cs)} claims")
    for r in rs:
        ev = sim.events[r["event"]] if 0 <= r["event"] < len(sim.events) else None
        if not (ev is not None and ev.kind == "tell" and ev.actor == aid and ev.data["to"] == r["to"] != aid
                and ev.tick == r["tick"] and r["origin"] in {c["origin"] for c in cs} and r["for"] == ev.data["for"]
                and set(r) - {"tried", "ask"} == {"to", "origin", "for", "event", "tick", "day"}
                and r.get("ask") == ev.data.get("ask") and r.get("ask", COME_ASK) == COME_ASK
                and r["day"] == ev.data["day"] >= r["tick"] // TICKS_PER_DAY):
            out.append(f"agent {aid} open tell {r}")
    if "relays" in a and not rs:
        out.append(f"agent {aid} keeps an empty list of tells")
    if len({(r["to"], r["origin"]) for r in rs}) != len(rs):  # said again, a promise is still one tell
        out.append(f"agent {aid} holds one tell twice")
    done = a.get("relayed", [])  # R12: how its tells ended, kept while their claims are
    for d in done:
        if not (set(d) == {"to", "for", "origin", "end"} and d["end"] in ("told", "lapsed") and d["to"] != aid
                and all(type(d[k]) is int and 0 <= d[k] < n for k in ("to", "for"))
                and any(c["origin"] == d["origin"] and c["by"] == d["for"] for c in cs)
                and not any((r["to"], r["origin"]) == (d["to"], d["origin"]) for r in rs)):
            out.append(f"agent {aid} ended tell {d}")
    if len({(d["to"], d["origin"]) for d in done}) != len(done) or ("relayed" in a and not done):
        out.append(f"agent {aid} keeps a tell's end twice, or an empty list of them")
    day = sim.state["tick"] // TICKS_PER_DAY
    for by in sorted({str(r["for"]) for r in rs} | set(a.get("tell_day", {}))):  # R10, F-e: per player, the tells on
        book = a.get("tell_day", {}).get(by, {})  # each errand day within `a_day`, and those open within `open`
        mine = [r for r in rs if r["for"] == int(by)]
        if not (book and len(mine) <= rl["open"] and all(type(k) is int and 1 <= k <= rl["a_day"] for k in book.values())
                and all(sum(r["day"] == int(d) for r in mine) <= k for d, k in book.items())
                and all(str(r["day"]) in book for r in mine)):
            out.append(f"agent {aid} tells taken for {by}: {book}, {len(mine)} open")
    ov = a["override"]
    if ov and ov["do"] == "tell" and not any(r["event"] == ov["relay"] and r["to"] == ov["target"] and r["day"] <= day
                                             for r in rs):
        out.append(f"agent {aid} tell errand {ov} with no open tell whose day has come")
    comes = a.get("comes", [])  # relay-3: the requests it said yes to, open or ended, one per line
    for c in comes:
        ev = sim.events[c["event"]] if type(c.get("event")) is int and 0 <= c["event"] < len(sim.events) else None
        if not (ev is not None and ev.kind == "come" and ev.actor == aid and ev.data["to"] == c["to"] != aid
                and ev.tick == c["tick"] and set(c) - {"tried", "end"} == {"to", "origin", "event", "tick", "via"}
                and ev.parents and type(ev.parents[0]) is int and 0 <= ev.parents[0] < ev.id
                and c["via"] == sim.events[ev.parents[0]].actor
                and c.get("end", "came") in ("came", "lapsed") and not ("end" in c and "tried" in c)
                and ("end" not in c or c["origin"] in {x["origin"] for x in cs})):
            out.append(f"agent {aid} request {c}")
    if len({c["origin"] for c in comes}) != len(comes) or ("comes" in a and not comes):
        out.append(f"agent {aid} holds one request twice, or an empty list of them")
    if ov and ov.get("come") is not None and not (ov["do"] == "seek" and any(
            c["event"] == ov["come"] and c["to"] == ov["target"] and "end" not in c for c in comes)):
        out.append(f"agent {aid} errand {ov} with no open request to go to them")
    # relay-3b (A, C): a held draw is one per asker, made at a `told` to this villager that carried that asker's
    # request, a yes only while its request is open, and a no never beside an open one (Review at #141)
    drawn = a.get("drawn", [])
    for d in drawn:
        ev = sim.events[d["event"]] if type(d.get("event")) is int and 0 <= d["event"] < len(sim.events) else None
        if not (set(d) == {"to", "drawn", "event"} and ev is not None and ev.kind == "told" and ev.data["to"] == aid
                and ev.data["for"] == d["to"] != aid and d["drawn"] in ("yes", "no")
                and (d["drawn"] == "yes") == any(c["to"] == d["to"] and "end" not in c for c in comes)):
            out.append(f"agent {aid} held draw {d}")
    if len({d["to"] for d in drawn}) != len(drawn) or ("drawn" in a and not drawn):
        out.append(f"agent {aid} holds two draws for one asker, or an empty list of them")
    return out


def recipient_violations(events: list[Event], start: int = 0, places=None) -> list[str]:
    """Engine 157 (P1-5; Contracts._meet_due, _plan_go, _missed_other), from the log alone: the one owed a confirmed
    hand or come at a place and an hour decides once whether to be there: a keyed roll (a `weighed` "as" "recipient"
    on its own stream meet:{a}:{contract}:{clause} at the clause's `at`, recomputable from the seed, kept only under
    its limit) or, where causes decide, its rule (cause_violations holds that `resolved`); a `deliver_due` "as"
    "recipient" is its walk there, by the one the clause is owed to, citing the contract and a decision of its own to
    go (neither ever a body a player held then: where it goes to be owed is the player's); and a `missed` says where the other side was (`other`: its place, None on the way, its doing, and `seen` 1
    where the one who owes saw them) only with MISSED_OTHER."""
    from . import contracts as _C
    from .rng import Rng
    out, decided = [], {}
    seed = events[0].data.get("seed") if events and events[0].kind == "genesis" else None
    held = _body_at(events, start, lambda e: e.kind in ("weighed", "resolved", "deliver_due")
                    and e.data.get("as") == "recipient")  # a held body's way to a meeting is its player's
    out += [f"event {i}: the rule weighed or walked a player's body to be owed" for i, body in sorted(held.items())
            if body == events[i].actor]

    def clause(e):
        con = _e154_event(events, e.data.get("contract"), e.id)
        cls = (con.data.get("clauses") or []) if con is not None and con.kind == "contract" else []
        i = e.data.get("clause")
        return con, (cls[i] if type(i) is int and 0 <= i < len(cls) else None)
    for e in events[start:]:
        d = e.data
        if e.kind == "weighed" and d.get("as") == "recipient":
            con, c = clause(e)
            ok = c is not None and "confirmed" in con.data and c["to"] == e.actor and c["by"] == d.get("to") \
                and "place" in c and "at" in c and e.origin == "chance" and e.parents == [con.id] \
                and d.get("stream") == f"meet:{e.actor}:{con.id}:{d['clause']}" and d.get("index") == c["at"] \
                and type(d.get("roll")) is int and type(d.get("limit")) is int and 0 <= d["limit"] <= 1000 \
                and d.get("keeps") == int(d["roll"] < d["limit"]) and (con.id, d["clause"]) not in decided \
                and (seed is None or d["roll"] == Rng(seed).at(d["stream"], d["index"], 0, 999))
            decided[(d.get("contract"), d.get("clause"))] = e.id
            if not ok:
                out.append(f"event {e.id}: the one owed a meeting rolled as the log doesn't give: {d}")
        elif e.kind == "deliver_due" and "as" in d:
            con, c = clause(e)
            why = _e154_event(events, e.parents[1] if len(e.parents) == 2 else None, e.id)
            ok = d["as"] == "recipient" and c is not None and "confirmed" in con.data and c["to"] == e.actor \
                and c["by"] == d.get("to") and c["kind"] in ("hand", "come") and d.get("place") == c.get("place") \
                and "at" in c and e.parents[:1] == [con.id] and why is not None \
                and why.kind in ("weighed", "resolved") and why.data.get("as") == "recipient" and why.actor == e.actor \
                and (why.data.get("contract"), why.data.get("clause")) == (con.id, d["clause"]) \
                and why.data.get("keeps") == 1
            if not ok:
                out.append(f"event {e.id}: a walk to be owed {d} that no decision of the one owed gives")
        elif e.kind == "missed" and "other" in d:
            o = d["other"]
            if not _C.MISSED_OTHER or not isinstance(o, dict) or not {"place", "activity"} <= set(o) \
                    or not set(o) <= {"place", "activity", "seen"} or o.get("seen", 1) != 1 \
                    or not (o["place"] is None or places is None or o["place"] in places) \
                    or not isinstance(o["activity"], str):
                out.append(f"event {e.id}: a missed says where the other was as the log doesn't give: {o}")
    return out


def come_violations(events: list[Event], start: int = 0) -> list[str]:
    """relay-3, from the log alone: a `come` follows a `told` that delivered a tell holding the request, to the one
    who now says yes, for the one who asked, on a roll under its limit, and once for a line and a hearer; a
    `come_due`, a `came` and a `come_lapsed` belong to an open `come` of the same villager; a `came` ends the
    errand that reached; a `come_lapsed` comes a day or more after the yes; and a body a player holds walks no such
    errand: none sets off in it, and one under way when the player took it ends in no `came` within IDLE_TICKS of
    the player's last order, or ever where the hold is free (Review at #138). An errand that a step of the villager's own cut short sets off
    again, as a tell's does. That the two stand together at a `came` is presence_violations' (TOGETHER)."""
    out = []
    bodies = _body_at(events, start, lambda e: e.kind == "come_due")
    fresh, body, order = set(), None, 0  # the `came` events of a body a player held and had ordered within the hour
    if any(e.kind == "came" for e in events[start:]):
        for e in events:
            if e.kind in ("possess", "release"):
                body, order = (e.data.get("agent"), e.tick) if e.kind == "possess" else (None, order)
            elif e.kind == "act" and e.origin == "player":
                order = e.tick
            elif e.id >= start and e.kind == "came" and body == e.actor and (e.tick - order < IDLE_TICKS
                                                                             or _free_log(events)):
                fresh.add(e.id)
    for e in events[start:]:
        d = e.data
        if e.kind == "come":
            told = _e154_event(events, e.parents[0], e.id) if e.parents else None
            tell = _e154_event(events, told.parents[-1], told.id) if told is not None and told.kind == "told" and told.parents else None
            ok = (tell is not None and tell.kind == "tell" and tell.data.get("ask") == COME_ASK
                  and told.data["to"] == e.actor and tell.data["for"] == d["to"] != e.actor
                  and type(d["roll"]) is int and type(d["limit"]) is int and 0 <= d["roll"] < d["limit"] <= 1000)
            if not ok or any(x.kind == "come" and x.data["stream"] == d["stream"] for x in events[:e.id]):
                out.append(f"event {e.id}: come {d}" + ("" if ok else f" on {told and told.kind}"))
        elif e.kind in ("come_due", "came", "come_lapsed"):
            c = _e154_event(events, e.parents[-1 if e.kind == "came" else 0], e.id) if e.parents else None
            ok = c is not None and c.kind == "come" and c.actor == e.actor and c.data["to"] == d["to"]
            ended = ok and [x.id for x in events[c.id:e.id] if x.kind in ("came", "come_lapsed")
                            and x.parents and x.parents[-1 if x.kind == "came" else 0] == c.id]
            if not ok or ended:
                out.append(f"event {e.id}: {e.kind} {d} on no open request" + (f", ended at {ended}" if ended else ""))
                continue
            if (e.kind == "come_due" and bodies[e.id] == e.actor) or e.id in fresh:
                out.append(f"event {e.id}: an errand walked by a player's body")
            p0 = _e154_event(events, e.parents[0], e.id) if e.parents else None
            if e.kind == "came" and (p0 is None or p0.kind != "come_due" or p0.parents[:1] != [c.id]):
                out.append(f"event {e.id}: came on {p0 and p0.kind}")
            c0 = _e154_event(events, c.parents[0], c.id) if c.parents else None
            if e.kind == "came" and (set(d) != {"to", "via"} or c0 is None or d["via"] != c0.actor):
                out.append(f"event {e.id}: came {d}, not through the one who told it")  # relay-3b (D)
            if e.kind == "come_lapsed" and e.tick - c.tick < TICKS_PER_DAY:
                out.append(f"event {e.id}: a request lapsed {e.tick - c.tick} ticks after its yes")
    return out


def _body_at(events: list[Event], start: int, wanted) -> dict[int, int | None]:
    """Whose body a player held as each `wanted` event from `start` on was logged, by event id: read from the log's
    own `possess` and `release` events, in order. The log is walked only when there is such an event."""
    out, body = {}, None
    if any(wanted(e) for e in events[start:]):
        for e in events:
            if e.kind in ("possess", "release"):
                body = e.data.get("agent") if e.kind == "possess" else None
            elif e.id >= start and wanted(e):
                out[e.id] = body
    return out


def relay_violations(events: list[Event], start: int = 0, possessed=None) -> list[str]:
    """relay-1, from the log alone: a `tell` is taken by a villager for a line or act of the player's body, on its
    own reply that named the target (or a mind's event of its own, for a loop that calls the verb), to someone who is
    neither of the two; a
    `tell_due`, `told` or `lapsed` cites the `tell` of its own actor and target; a tell ends once, in a `told` or a
    `lapsed`; a `tell_due` comes on or after its tell's errand day; and a `lapsed` comes a day or more after its
    tell was taken and after its errand day began. relay-1b (F-e): a tell's errand day is the first day, from the
    day it was taken, with fewer than the stake's `a_day` of that villager's tells for that player on it, and a
    villager holds at most the stake's `open` tells open for one player (R10). A talk passes at most one claim to
    each side. body-claims-1: no claim passes to or from a body a player holds, so no `told` is by it or to it, and
    no talk it is in passes a claim."""
    out = []
    bodies = _body_at(events, start, lambda e: e.kind == "told" or (e.kind == "talk" and "claims" in e.data))
    rl = (events[0].data.get("population", {}).get("stakes", {}).get("relay") or {}) \
        if events and events[0].kind == "genesis" else {}
    sayback = bool((events[0].data.get("population", {}).get("stakes", {}).get("talk") or {}).get("sayback")) \
        if events and events[0].kind == "genesis" else False
    cap, most = rl.get("a_day"), rl.get("open")
    for e in events[start:]:
        d = e.data
        if e.kind == "tell":
            src = _e154_event(events, e.parents[0], e.id) if e.parents else None
            ok = (src is not None and d["to"] not in (e.actor, d["for"]) and d["for"] != e.actor and e.parents[-1] == d["claim"]
                  and (src.data.get("tell") == d["to"] and src.data["with"] == d["for"] if src.kind == "reply"
                       else not sayback and src.origin == "mind")
                  and src.actor == e.actor)
            if not ok:
                out.append(f"event {e.id}: tell {d} on {src and src.kind} {src and src.data}")
            if cap is not None:
                mine = [x for x in events[:e.id] if x.kind == "tell" and x.actor == e.actor and x.data["for"] == d["for"]]
                on = [sum(x.data["day"] == day for x in mine) for day in range(e.tick // TICKS_PER_DAY, d["day"] + 1)]
                if not (on and on[-1] < cap and all(k >= cap for k in on[:-1])):
                    out.append(f"event {e.id}: tell {d} is not on the first day with room (cap {cap}): {on}")
                ended = {x.parents[-1] for x in events[:e.id] if x.kind in ("told", "lapsed") and x.actor == e.actor}
                if most is not None and sum(x.id not in ended for x in mine) >= most:
                    out.append(f"event {e.id}: tell {d} taken with {most} open already")
        elif e.kind in ("tell_due", "told", "lapsed"):
            t = _e154_event(events, e.parents[-1], e.id) if e.parents else None
            ok = t is not None and t.kind == "tell" and t.actor == e.actor and t.data["to"] == d["to"] and t.data["for"] == d["for"]
            ended = [x.id for x in events[t.id:e.id] if x.kind in ("told", "lapsed")
                     and x.parents and x.parents[-1] == t.id] if ok else []
            late = ok and e.tick - max(t.tick, t.data["day"] * TICKS_PER_DAY) < TICKS_PER_DAY
            if not ok or ended or (e.kind == "lapsed" and late) or (
                    ok and e.kind == "tell_due" and e.tick // TICKS_PER_DAY < t.data["day"]):
                out.append(f"event {e.id}: {e.kind} {d} on {t and t.kind} {t and t.data}" + (f", ended at {ended}" if ended else ""))
            if e.kind == "told" and bodies[e.id] is not None and bodies[e.id] in (e.actor, d["to"]):
                out.append(f"event {e.id}: a claim told by a player's body, or to it")
        elif e.kind == "talk" and "claims" in d:
            got = [x for x, _ in d["claims"]]
            if not (got and set(got) <= {e.actor, d["with"]} and len(set(got)) == len(got)):
                out.append(f"event {e.id}: talk passes claims {d['claims']}")
            if bodies[e.id] is not None and bodies[e.id] in (e.actor, d["with"]):
                out.append(f"event {e.id}: a talk with a player's body passes a claim")
    return out


VOICE_WHYS = ("asleep", "body", "sick", "no claim", "share", "gone", "in flight", "busy", "no words")


def _said_back(e: Event) -> bool:
    return e.kind == "voiced" and e.data.get("turn") == SAYBACK_TURN


def sayback_violations(events: list[Event], start: int = 0) -> list[str]:
    """R4 (Steering 2026-12-11 14:49Z), from the log alone: a line said back (`voiced`, turn `sayback`) comes right
    after the contract it cites, one a reading booked of a villager's reply (`vow` or `bring`), in the same tick; it
    is said by the villager who owes that contract's first clause, to the one it is owed, the body a player held; its
    words are sayback_says of that clause at that tick; and neither of the two said another line between the reply
    and the booking (never stale)."""
    out = []
    bodies = _body_at(events, start, _said_back)
    for e in events[start:]:
        if not _said_back(e):
            continue
        d, cid = e.data, e.data.get("contract")
        con = events[cid] if type(cid) is int and 0 <= cid < e.id else None
        c = con.data["clauses"][0] if con is not None and con.kind == "contract" else None
        rid = None if c is None else con.data["vow"] if "vow" in con.data else con.data.get("bring")
        agents = None
        if con and "declared" in con.data and _declared_contract(events, con):
            rid = events[con.data["declared"]].parents[1]
            pop = events[0].data["population"]
            agents = {i: {**a, "home": pop["families"][a["family"]]["home"]} for i, a in enumerate(pop["agents"])}
        ok = (type(rid) is int and set(d) == {"to", "says", "contract", "turn"} and e.parents == [cid]
              and e.id == cid + 1 and e.tick == con.tick and e.origin == "rule"
              and (e.actor, d["to"]) == (c["by"], c["to"]) == (con.actor, con.data["with"])
              and bodies.get(e.id) == d["to"] and d["says"] == sayback_says(c, e.tick, TICKS_PER_DAY, agents)
              and not any(sayback_intervenes(x) and x.actor in (e.actor, d["to"]) for x in events[rid + 1:cid]))
        if not ok:
            out.append(f"event {e.id}: a line said back {d} that is not its booking's")
    return out


def voice_violations(sim: Sim, start: int = 0) -> list[str]:
    """relay-2b, the lines said aloud. Nothing of it in a world without the voice stake: no queue, no call out, no
    `mind_pass`, `mind_heard`, `voiced` or `unvoiced` event. With it: a pass that waits, and a call that is out, are
    whole and name two different villagers, one call a villager; a teller's `voiced` cites its own `mind_pass`, the
    talk or `told` the claim passed in (in which it told that listener) and the claim's first cause; a listener's
    `voiced` cites its own `mind_heard` and the teller's `voiced` it answers, said to it; each pass is said aloud at
    most once and answered at most once; a teller is asked for at most the stake's `a_day` lines on a day, and the
    last of them is never said for a claim that is neither a theft nor a refusal (the kind order); a line said
    aloud is words and nothing else: it has some, it carries no act, and no step or receipt starts on a voice call;
    and no line is said by a player's body or to it. heard-1: a pass marked `apart` (it landed out of reach) waits
    for no answer and gets none."""
    st, events = sim.state, sim.events
    vc = st.get("stakes", {}).get("relay", {}).get("voice")
    n, out = len(st["agents"]), []
    kinds = ("mind_pass", "mind_heard", "mind_plea", "mind_plea_back", "voiced", "unvoiced")
    if vc is None:
        if "voice" in st or "voicing" in st:
            out.append("a pass waits to be said aloud, or a voice call is out, without the voice stake")
        return out + [f"event {e.id}: {e.kind} without the voice stake" for e in events[start:]
                      if e.kind in kinds and not _said_back(e)]  # R4: a line said back is the contracts' own
    who = lambda i: type(i) is int and 0 <= i < n  # noqa: E731
    cs = st.get("stakes", {}).get("contracts")
    lines = cs is not None and not {**CONTRACT_DEFAULTS, **cs}["plea_words"]  # plea-lines: pleas in the engine's words
    for q in list(st.get("voice", [])) + [f["q"] for f in st.get("voicing", {}).values()]:
        if q.get("k") in ("plea", "plea_back"):  # contract-3: a plea's line waits on its plea, an answer on the line
            ev = events[q["event"]] if type(q.get("event")) is int and 0 <= q["event"] < len(events) else None
            if not (set(q) == {"k", "by", "to", "origin", "event"} and who(q["by"]) and who(q["to"]) and q["by"] != q["to"]
                    and ev is not None and (ev.kind, q["origin"]) == (("plea", ev.id) if q["k"] == "plea" else
                                                                      ("voiced", ev.data.get("plea")))
                    and not ev.data.get("apart")):
                out.append(f"voice entry {q}")
            continue
        if not (set(q) - {"come"} == {"k", "by", "to", "origin", "event"} and q.get("come", "yes") in ("yes", "no")
                and q["k"] in ("pass", "heard") and who(q["by"])
                and who(q["to"]) and q["by"] != q["to"] and 0 <= q["origin"] < q["event"] < len(events)
                and events[q["event"]].kind in (("voiced",) if q["k"] == "heard" else ("talk", "told"))
                and not (q["k"] == "heard" and events[q["event"]].data.get("apart"))):
            out.append(f"voice entry {q}")
    for key, f in st.get("voicing", {}).items():
        if not (set(f) == {"req", "prompt_tokens", "due", "q"} and str(f["q"]["by"]) == key
                and st["tick"] <= f["due"] <= st["tick"] + 2):
            out.append(f"voice call out for {key}: due {f.get('due')}")
    if ("voice" in st and not st["voice"]) or ("voicing" in st and not st["voicing"]):
        out.append("an empty voice queue or flight table is kept")
    bodies = _body_at(events, start, lambda e: e.kind == "voiced")  # whose body a player had as each line was said
    for e in events[start:]:
        d = e.data
        if e.kind == "mind_pass":
            day = d.get("filed", e.tick) // TICKS_PER_DAY
            asked = sum(1 for x in events[:e.id] if x.kind == "mind_pass" and x.actor == e.actor
                        and x.data.get("filed", x.tick) // TICKS_PER_DAY == day)
            src = _e154_event(events, e.parents[0] if e.parents else None, e.id)
            if src is None or not (asked < vc["a_day"] and src.kind in ("talk", "told") and d.get("attempt") == 3
                                   and e.actor in (src.actor, src.data.get("with"))
                                   and not any(x.kind == "mind_pass" and x.actor == e.actor and x.parents
                                               and x.parents[0] == src.id for x in events[src.id:e.id])):
                out.append(f"event {e.id}: mind_pass {d} on {src.kind if src else None}, {asked} asked that day already")
        elif e.kind == "mind_heard":
            src = _e154_event(events, e.parents[0] if e.parents else None, e.id)
            ok = (src is not None and src.kind == "voiced" and src.data.get("turn") == "pass" and src.data["to"] == e.actor
                  and not src.data.get("apart")  # heard-1: a line that landed out of reach isn't answered
                  and d.get("attempt") == 4 and set(d) <= {"kind", "attempt", "filed"}
                  and not any(x.kind == "mind_heard" and x.parents and x.parents[0] == src.id
                              for x in events[src.id:e.id]))
            if not ok:
                out.append(f"event {e.id}: mind_heard {d} on {src.kind if src else None} {src.data if src else None}")
        elif e.kind in ("mind_plea", "mind_plea_back"):
            # contract-3: an asker's line cites its plea, and is its asker's; an answer cites the line said to it
            src = _e154_event(events, e.parents[0] if e.parents else None, e.id)
            ok = src is not None and (
                (src.kind == "plea" and src.actor == e.actor and d.get("attempt") == 6) if e.kind == "mind_plea" else
                (src.kind == "voiced" and src.data.get("turn") == "plea" and src.data["to"] == e.actor
                 and not src.data.get("apart") and d.get("attempt") == 7))
            ok = ok and set(d) <= {"kind", "attempt", "filed"} and not any(
                x.kind == e.kind and x.parents and x.parents[0] == src.id for x in events[src.id:e.id]) and not lines
            if not ok:
                out.append(f"event {e.id}: {e.kind} {d} on {src.kind if src else None} {src.data if src else None}")
        elif _said_back(e):
            continue  # R4: a line said back to the player, held by sayback_violations
        elif e.kind == "voiced" and d.get("turn") in ("plea", "plea_back"):
            # plea-lines: in the engine's words a line cites no call, and says exactly the words its plea holds
            m = None if lines else _e154_event(events, e.parents[0] if e.parents else None, e.id)
            p = events[d["plea"]] if type(d.get("plea")) is int and 0 <= d["plea"] < e.id else None
            ok = (p is not None and p.kind == "plea" and isinstance(d["says"], str) and d["says"] != "" and who(d["to"])
                  and set(d) - {"apart"} == {"to", "says", "plea", "turn"} and bool(e.parents) and e.parents[-1] == p.id
                  and (lines or (m is not None and m.kind == f"mind_{d['turn']}" and m.actor == e.actor and m.id == e.id - 1)))
            if ok and lines:
                pd, names = p.data, [a["name"] for a in st["agents"]]
                due = due_words(pd["due"], TICKS_PER_DAY)
                ok = d["says"] == (plea_says(names[d["to"]], pd["rule"], pd["price"], due) if d["turn"] == "plea" else
                                   plea_back_says(names[d["to"]], pd["rule"], pd["yes"], pd["price"], due))
            if ok and d["turn"] == "plea":
                ok = (e.actor, d["to"]) == (p.actor, p.data["to"]) and e.parents == [x.id for x in (m, p) if x]
            elif ok:
                line = _e154_event(events, e.parents[-2] if len(e.parents) >= 2 else None, e.id)
                ok = (line is not None and (e.actor, d["to"]) == (p.data["to"], p.actor)
                      and len(e.parents) == 3 - lines and line.kind == "voiced"
                      and line.data.get("turn") == "plea" and (m is None or (m.parents and m.parents[0] == line.id)))
            if not ok:
                out.append(f"event {e.id}: voiced {d}")
            if bodies[e.id] is not None and bodies[e.id] in (e.actor, d.get("to")):
                out.append(f"event {e.id}: a line said aloud by a player's body, or to it")
        elif e.kind == "voiced":
            m = _e154_event(events, e.parents[0] if len(e.parents) == 3 else None, e.id)
            src = _e154_event(events, e.parents[1] if len(e.parents) == 3 else None, e.id)
            ok = (m is not None and src is not None and m.actor == e.actor and who(d["to"]) and d["to"] != e.actor
                  and e.parents[2] == d["claim"] and m.id == e.id - 1 and isinstance(d["says"], str) and d["says"] != ""
                  and bool(m.parents) and m.parents[0] == src.id and set(d) - {"apart"} == {"to", "says", "claim", "turn"})
            if ok and d["turn"] == "pass":
                told = src.data.get("with") if src.kind == "talk" else src.data.get("to")
                ok = (m.kind == "mind_pass"
                      and ((src.kind == "talk" and {e.actor, d["to"]} == {src.actor, told})
                           or (src.kind == "told" and (src.actor, told) == (e.actor, d["to"]))))
                # the kind order: the last line of a teller's day is a theft's or a refusal's. The claim's kind is
                # read where anyone still holds it; one nobody holds any more is not checked
                k = next((c["k"] for o in st["agents"] for c in o.get("claims", []) if c["origin"] == d["claim"]), None)
                day = m.data.get("filed", m.tick) // TICKS_PER_DAY
                nth = sum(1 for x in events[:m.id + 1] if x.kind == "mind_pass" and x.actor == e.actor
                          and x.data.get("filed", x.tick) // TICKS_PER_DAY == day)
                if ok and k is not None and RANK[k] > 1 and nth >= vc["a_day"]:
                    out.append(f"event {e.id}: line {nth} of the day's {vc['a_day']} said aloud for a {k} claim")
            elif ok:
                ok = d["turn"] == "heard" and m.kind == "mind_heard" and src.kind == "voiced" and src.actor == d["to"]
            if not ok:
                out.append(f"event {e.id}: voiced {d} on {m.kind if m else None} and {src.kind if src else None}"
                           f" {src.data if src else None}")
            if bodies[e.id] is not None and bodies[e.id] in (e.actor, d.get("to")):
                out.append(f"event {e.id}: a line said aloud by a player's body, or to it")
        elif e.kind == "unvoiced":
            src = _e154_event(events, e.parents[0] if e.parents else None, e.id)
            landed = src is not None and src.kind == f"mind_{d.get('turn')}"  # the reply came and was not said
            want = {"pass": ("talk", "told"), "plea": ("plea",)}.get(d.get("turn"), ("voiced",))
            ok = (src is not None and set(d) == {"to", "turn", "why"} and d["why"] in VOICE_WHYS
                  and d["turn"] in ("pass", "heard", "plea", "plea_back")
                  and who(d["to"]) and d["to"] != e.actor
                  and ((landed and d["why"] in ("no words", "body") and src.actor == e.actor and src.id == e.id - 1)
                       or (not landed and d["why"] != "no words" and src.kind in want)))
            if not ok:
                out.append(f"event {e.id}: unvoiced {d} on {src.kind if src else None}")
        elif e.parents and type(e.parents[0]) is int and 0 <= e.parents[0] < e.id \
                and events[e.parents[0]].kind in ("mind_pass", "mind_heard", "mind_plea", "mind_plea_back"):
            out.append(f"event {e.id}: {e.kind} on a voice call, whose words start nothing")
    return out


def answer_violations(events: list[Event], start: int = 0) -> list[str]:
    """answer-stays (engine 54), from the log alone: the one spoken to doesn't set off before it has answered. An
    answer marked `apart` within LISTEN_TICKS of its line or offer is the speaker's doing (the body walked out of
    reach): the one who answers started no walk between the two. Past LISTEN_TICKS the listener was free to go, and
    so was one that had used its SPOKEN_CALLS for the day when it set off (its answers that day, counted from the
    log). The day is the walk's, not the answer's: one with no call left, spoken to in a day's last ticks, is free
    to go, and answers from where it then is when the day turns and its calls are new."""
    out = []
    for r in events[start:]:
        if r.kind != "reply" or not r.data.get("apart") or not r.parents:
            continue
        asked = _e154_event(events, r.parents[0], r.id)
        line = _e154_event(events, asked.parents[0], asked.id) \
            if asked is not None and asked.kind == "mind_answer" and asked.parents else None
        if line is None or line.kind not in ("said", "offered") or r.tick - line.tick > LISTEN_TICKS:
            continue
        for e in events[line.id + 1:r.id]:
            if e.kind != "activity" or e.actor != r.actor or "from" not in e.data:
                continue
            day = e.tick // TICKS_PER_DAY
            if sum(1 for x in events[:e.id] if x.kind == "mind_answer" and x.actor == r.actor
                   and x.tick // TICKS_PER_DAY == day) >= (_S.SPOKEN_CALLS if SPOKEN_CALLS is None else SPOKEN_CALLS):
                continue
            out.append(f"event {r.id}: an answer said out of reach, and the one who gave it had set off "
                       f"(event {e.id}) before answering event {line.id}")
            break
    if _SW.UNHELD_HONEST and events and _e154():  # Engine 156 (P0-1); 153 had no unheld turn to mark (_e154)
        out += _e156_unheld_reply_violations(events, start)
    return out


def _e156_unheld_reply_violations(events: list[Event], start: int = 0) -> list[str]:
    """Engine 156 (P0-1, honest unheld replies), from the log alone: every reply to an answer that cites an `unheld`
    event (a turn that answers a line that held nothing) carries `held` "unheld", the villager's own words too; a reply
    with `guard` is one of those, its guard is "accept", the answer's own words (its raw output's `says`, cleaned as
    Talk._reply cleans them) accept something (lexicon.ACCEPTS), and it says the engine's line instead
    (_e156_unheld_line). No `guard` anywhere else."""
    names = [x["name"] for x in events[0].data["population"]["agents"]]
    out = []
    for r in events[start:]:
        if r.kind != "reply":
            continue
        m = _e154_event(events, r.parents[0], r.id) if r.parents else None
        u = next((events[p] for p in (m.parents if m is not None and m.kind == "mind_answer" else ())
                  if _e154_event(events, p, m.id) is not None and events[p].kind == "unheld"), None)
        if u is not None and r.data.get("held") != "unheld":
            out.append(f"event {r.id}: a reply to a line that held nothing (event {u.id}) without `held`")
        if "guard" not in r.data:
            continue
        try:
            o = json.loads((m.mind or {})["raw_output"]) if m is not None else None
        except (ValueError, TypeError, KeyError, RecursionError):
            o = None
        own = _e155_says(o.get("says"), names) if isinstance(o, dict) else ""
        if u is None or r.data["guard"] != "accept" or not own or not _L.accepts(own) \
                or r.data.get("says") != _e156_unheld_line(events, m, u, r.id):
            out.append(f"event {r.id}: a reply guarded {r.data['guard']!r} that isn't the engine's line for a yes said"
                       f" on a turn that held nothing: {r.data.get('says')!r}")
    return out


class Taps:
    """typed-acts (Steering 2026-12-10 15:24Z, 15:50Z, 16:00Z), followed from the log: for each villager, the goods
    (food, coin or both) that the player's last act toward them handed them (a chip: a yes to their ask, give_food,
    give_coin, settle; or a typed yes; a yes to a seller's quote hands it coin) and the tick it did, while the player has said them no line since; and, for
    each line said, what stood for its listener as it was said, if the hour an ask waits had not passed."""

    def __init__(self):
        self.held, self.acts, self.yes, self.lines, self.skipped, self.n = {}, {}, {}, {}, 0, 0
        self.price = None
        self.good_prices = {}
        self.refused = {}  # refused-gift memory: a typed line's `said` event -> what its refused gift came to

    def see(self, e: Event, events: list):
        d, self.n = e.data, e.id + 1
        if e.kind == "genesis":
            self.good_prices = {g: row["price"] for g, row in
                                ((d.get("population", {}).get("stakes", {}).get("goods") or {}).get("items") or {}).items()}
        elif e.kind == "good_price":
            self.good_prices[d["good"]] = d["price"]
        if e.kind == "price":
            self.price = d["price"]
        m = _e154_event(events, e.parents[0] if e.kind == "receipt" and e.parents and not d["ok"] else None, e.id)
        if m is not None and m.parents:  # refused-gift memory: a typed gift refused
            gives = typed_gift(m)
            if gives is not None and d["action"] in (f"give_{gives[0]}", "offer") \
                    and type(m.parents[0]) is int and 0 <= m.parents[0] < m.id:
                self.refused[m.parents[0]] = refused_x(d["why"], *gives)
        if e.kind in ("possess", "release"):
            self.held, self.acts, self.yes = {}, {}, {}
        elif e.kind == "act" and type(d.get("target")) is int and d["action"] not in SAY_ACTS:
            self.held.pop(d["target"], None)
            self.acts[e.id] = d["target"]
        elif e.kind == "said" and "with" in d:
            goods, tick = self.held.pop(d["with"], (None, 0))
            self.lines[e.id] = goods if e.tick < tick + ASK_WAIT_TICKS else None
        elif e.kind == "receipt" and e.parents and d["ok"]:
            p0 = _e154_event(events, e.parents[0], e.id)
            if p0 is not None and p0.id in self.acts and d["action"] in ("give_food", "give_coin") \
                    and d["why"] in ("gave", "paid"):
                self.held[d["to"]] = [d["action"][5:]], e.tick
            elif p0 is not None and p0.id in self.acts and d["action"] == "settle":
                words = [events[p] for p in e.parents[1:] if type(p) is int and 0 <= p < e.id
                         and events[p].kind in ("kept", "mended")]
                if words:
                    moved = _e155_moved(events, words[0]) or {}
                    goods = [k for k in TW_GOODS if moved.get(k, 0)]
                    if _SD.OFFER_GIFT_SETTLES:  # Engine 155: every word its handover settled, and what it gifted past them
                        gift = _e155_gift(events, e, words[-1])
                        goods = [k for k in TW_GOODS if moved.get(k, 0) or gift.get(k, 0)
                                 or any((_e155_moved(events, w) or {}).get(k, 0) for w in words[1:])]
                    if goods:
                        self.held[d["to"]] = goods, e.tick
            elif d["action"] == "agree" and p0 is not None and (p0.id in self.acts or p0.kind == "mind_yesno"):
                self.yes[e.id] = d["to"]
            elif d["action"] in ("ask_food", "ask_kin", "buy_from") and any(p in self.yes for p in e.parents[1:]):
                self.held[e.actor] = ["food"], e.tick
        elif e.kind == "deal" and d.get("ok") and d.get("move") in (BUY_MOVE, DEAL_MOVE) and any(p in self.yes for p in e.parents):
            if d["move"] == BUY_MOVE:
                self.held[e.actor] = ["coin"], e.tick  # two-step buy: the yes to the seller's quote paid it the price
            else:
                goods = [k for k in TW_GOODS if d.get("gives", {}).get(k, 0)]
                if goods:
                    self.held[d["to"]] = goods, e.tick


def _inv_at(inv_before: dict | None, events: list[Event], start: int, upto: int, actor: int, good: str,
            price_before: int | None = None) -> int | None:
    """Reconstruct `actor`'s inventory of `good` just before event `upto`, from tick-start `inv_before` or genesis."""
    if not events or events[0].kind != "genesis":
        return None
    pop = events[0].data["population"]
    stakes = pop.get("stakes", {})
    if inv_before is not None and actor in inv_before:
        have = inv_before[actor].get(good, 0)
        scan = events[start:upto]
        price = food_price_at(events, start) if price_before is None else price_before
    elif start == 0 and type(actor) is int and 0 <= actor < len(pop["agents"]):
        ag, goods_cfg = pop["agents"][actor], stakes.get("goods")
        if good == "food":
            have = ag["start"]["food"]
        elif good == "coin":
            pct = (goods_cfg or {}).get("coin_pct", 100)
            have = ag["start"]["coin"] * pct // 100
        else:
            row = (goods_cfg or {}).get("items", {}).get(good)
            have = (min(goods_cfg["start"], row["hold"]) if ag["role"] == row["maker"] else
                    (goods_cfg["first"] if row["use"] == "work" and ag["role"] in row["users"] else 0)) if row else 0
        scan = events[1:upto]
        price = opening_food_price(pop)
    else:
        return None
    if good == "food":
        fam = pop["families"][pop["agents"][actor]["family"]]["members"]
        for x in scan:
            xd = x.data
            if x.kind == "fire" and xd.get("family") == pop["agents"][actor]["family"]:
                have = 0
            elif x.kind in ("produce", "used") and x.actor == actor:
                have += xd.get("food", 0)
            elif x.kind == "eat" and xd.get("household", x.actor) == actor:
                have -= 1
            elif x.kind == "sell" and x.actor == actor:
                have -= xd["food"]
            elif x.kind == "deal" and xd.get("ok"):
                n = xd.get("food", 0) + (xd.get("gives") or {}).get("food", 0) - (xd.get("gets") or {}).get("food", 0)
                if xd.get("from") == actor:
                    have -= n
                elif xd.get("to") == actor:
                    have += n
            elif x.kind in ("kept", "mended"):
                n = (_e155_moved(events, x) or {}).get("food", 0)
                if x.actor == actor:
                    have -= n
                if xd.get("to") == actor:
                    have += n
            elif x.kind == "plea" and xd.get("yes") and xd.get("rule") == "lend":
                if x.actor == actor:
                    have += 1
                if xd.get("to") == actor:
                    have -= 1
            elif x.kind == "receipt" and xd.get("ok"):
                act = xd.get("action")
                if act == "buy_food" and x.actor == actor:
                    have += xd["food"]
                elif act in ("ask_food", "ask_kin", "buy_from", "steal"):
                    if x.actor == actor:
                        have += 1
                    if xd.get("victim", xd.get("to")) == actor:
                        have -= 1
                elif act in ("give_food", "barter") and "food" in xd:
                    if x.actor == actor:
                        have -= xd["food"]
                    if xd.get("to") == actor:
                        have += xd["food"]
        del fam
        return have
    if good == "coin":
        year = "year" in stakes
        for x in scan:
            xd = x.data
            if x.kind == "price":
                price = xd["price"]
            elif x.kind == "sell" and x.actor == actor:
                have += xd["food"] * (price - 1 if year else FARMER_SELL_PRICE)
            elif x.kind in ("produce", "sell_good", "alms") and x.actor == actor:
                have += xd.get("coin", 0)
            elif x.kind == "tithe" and x.actor == actor:
                have -= xd["coin"]
            elif x.kind == "purse":
                if xd.get("from") == actor:
                    have -= xd["coin"]
                if x.actor == actor:
                    have += xd["coin"]
            elif x.kind == "receipt" and xd.get("ok"):
                act = xd.get("action")
                if act == "buy_food" and x.actor == actor:
                    have -= xd["food"] * price
                elif act in STALL_SELLS and x.actor == actor:
                    have += xd["coin"]
                elif act in STALL_BUYS and x.actor == actor:
                    have -= xd["coin"]
                elif act == "buy_from" or "coin" in xd:
                    n = (xd["coin"] if "coin" in xd else price) if act == "buy_from" else xd["coin"]
                    if x.actor == actor:
                        have -= n
                    if xd.get("to") == actor:
                        have += n
            elif x.kind == "deal" and xd.get("ok"):
                n = (xd.get("gives") or {}).get("coin", 0) - (xd.get("gets") or {}).get("coin", 0) - xd.get("coin", 0)
                if xd.get("from") == actor:
                    have -= n
                elif xd.get("to") == actor:
                    have += n
            elif x.kind in ("kept", "mended"):
                n = (_e155_moved(events, x) or {}).get("coin", 0)
                if x.actor == actor:
                    have -= n
                if xd.get("to") == actor:
                    have += n
        return have
    for x in scan:
        xd = x.data
        if x.kind == "made" and x.actor == actor:
            have += (xd.get("goods") or {}).get(good, 0)
        elif x.kind == "spent" and xd.get("from", x.actor) == actor:
            have -= (xd.get("goods") or {}).get(good, 0)
        elif x.kind == "sell_good" and x.actor == actor:
            have -= (xd.get("goods") or {}).get(good, 0)
        elif x.kind == "deal" and xd.get("ok"):
            if xd.get("from") == actor:
                have -= (xd.get("gives") or {}).get(good, 0)
                have += (xd.get("gets") or {}).get(good, 0)
            elif xd.get("to") == actor:
                have += (xd.get("gives") or {}).get(good, 0)
                have -= (xd.get("gets") or {}).get(good, 0)
        elif x.kind in ("kept", "mended"):
            mv = _e155_moved(events, x) or {}
            if x.actor == actor:
                have -= mv.get(good, 0)
            if xd.get("to") == actor:
                have += mv.get(good, 0)
        elif x.kind == "receipt" and xd.get("ok") and isinstance(xd.get("goods"), dict):
            n = xd["goods"].get(good, 0)
            if not n:
                continue
            if "to" in xd:
                if x.actor == actor:
                    have += n
                elif xd["to"] == actor:
                    have -= n
            elif x.actor == actor:
                have += -n if str(xd.get("action", "")).startswith("sell_") else n
    return have


def _e156_gift_unsent(events: list[Event], gm: Event, inv_before, start: int, price_before) -> bool:
    """Engine 156: a typed gift reading that sends no give by rule. P0-3b (sim_interpret.QUESTION_GIFTS): a unified
    reading of a line put as a question, which is put to its listener as a dialogue deal (acts_violations and the
    dialogue deal's own checks hold it). P0-3a (sim_typed.NARRATION_GUARD): talk about a handover of that good to that
    listener within the hour, of a count the body doesn't hold."""
    tg = typed_gift(gm)
    if tg is None:
        return False
    line = _e154_event(events, gm.parents[0] if gm.parents else None, gm.id)
    if _SIN.QUESTION_GIFTS and gm.kind == "mind_interpret" and line is not None and line.kind == "said" \
            and _SIN.put_as_question(line.data.get("text")):
        return True
    body, (what, count) = gm.data.get("with", gm.data.get("speaker")), tg
    if not _STY.NARRATION_GUARD or type(body) is not int or not _STY.handed_lately(
            events, gm.id, body, gm.actor, what, gm.tick - _STY.NARRATION_TICKS):
        return False
    have = _inv_at(inv_before, events, start, gm.id, body, what, price_before=price_before)
    n = have if count == "all" else int(count) if isinstance(count, str) and count.isdigit() else 0
    return have is None or n is None or n < 1 or n > have


def typed_violations(sim: Sim, start: int = 0, taps: Taps | None = None, inv_before: dict | None = None,
                     price_before: int | None = None) -> list[str]:
    """typed-acts (engine 100), from the log: a reading (`mind_yesno`, `mind_hands`) is of a line the player's body
    said with no chip to the villager the event stands under, in that tick, and its `read` is what its recorded reply
    parses to; a `yesno` cites the ask it answers, that villager's own, of that body. A reading sends at most one act,
    the body's, in its own tick: a yes an `agree`, a no a `decline`, to the one who asked, and a neither nothing; a
    "gives now" of food or coin that pays nothing back a give of that good to the one spoken to, of the count read
    ("all": what it held, at least one): a gift, or paid toward a debt where the body owes them that good (player
    symmetry, Steering 2026-12-11 16:15Z: paid_violations holds it to the debt and to settle's rule); or the body's
    `settle` to them where the kept or mended word hands over exactly that; any other reading nothing. And the rule
    of the ledger the other way, from the state as the step left it: a typed gift that went through was not exactly
    what `settle` would have handed (checked where nothing between the two was kept, broken, missed, mended or
    promised later in the step; `taps.skipped` counts those).
    And one gift is never two (`taps`, a Taps that has seen the log up to `start`; made here when the whole log is
    read): a `hands` reading says under `tapped` the goods a chip of the player's handed its listener just before
    the line, exactly where the log holds one, and a gift of that good read from that line sends nothing."""
    import json
    from .sim_typed import GIVES, READ_EVENTS, YESNO_VALUES, hands_read, yesno_read
    events, out = sim.events, []
    talk = sim._talk_params()
    unified = talk["acts"] and talk["sayback"]
    lines, gift_readings = {}, []
    taps = Taps() if taps is None and (start == 0 or unified) else taps
    for e in events[taps.n:start] if taps is not None else ():  # steps taken beside the Checker
        taps.see(e, events)
    for e in events[start:]:
        d = e.data
        direct = e.kind == "mind_interpret" and d.get("attempt") == INTERPRET_LINE and unified
        if unified and e.kind == "said" and "move" not in d:
            lines[e.id] = []
        if e.parents and (direct or e.kind in READ_EVENTS) and e.parents[0] in lines:
            lines[e.parents[0]].append(e)
        if taps is not None:
            taps.see(e, events)
            if (e.kind == "mind_hands" or direct) and e.parents:
                prior = taps.lines.get(e.parents[0]) if talk["hands"] else None
                if d.get("tapped") != prior:
                    out.append(f"event {e.id}: a reading whose `tapped` isn't what a chip last handed {e.actor}")
        if talk["hands"] and (e.kind == "mind_hands" or (direct and talk.get("twoway") and sim._contract_params() is not None)):
            tg = typed_gift(e)
            if tg is not None:
                what_g, body_g = tg[0], d.get("with", d.get("speaker"))
                if what_g not in d.get("tapped", ()) and (what_g in GIVES or what_g in sim._counts()) \
                        and type(body_g) is int and _e154_held(events, body_g, e.id):
                    gift_readings.append(e)
        if e.kind == "deal" and d.get("move") == "offer" and d.get("ok") is True and d.get("gets") == {} and e.parents:
            m_src = _e154_event(events, e.parents[0], e.id)
            if m_src is not None and m_src.kind == "mind_interpret":
                tg = typed_gift(m_src)
                if tg is not None and tg[1] == "all" and m_src.id >= start:
                    what_g, body_g = tg[0], m_src.data.get("with", m_src.data.get("speaker"))
                    have_g = _inv_at(inv_before, events, start, m_src.id, body_g, what_g, price_before=price_before)
                    handed_g = (d.get("gives") or {}).get(what_g)
                    if have_g is not None:
                        if len(e.parents) == 1:
                            if type(handed_g) is not int or handed_g != have_g:
                                out.append(f"event {e.id}: count='all' deal {handed_g!r} != {have_g} held before {m_src.id}")
                        else:
                            moved_g = sum((_e155_moved(events, w) or {}).get(what_g, 0)
                                          for p in e.parents[1:]
                                          if (w := _e154_event(events, p, e.id)) is not None)
                            if type(handed_g) is not int or moved_g + handed_g != have_g:
                                out.append(f"event {e.id}: count='all' surplus deal {moved_g}+{handed_g!r} != {have_g}")
        if _STY.NARRATION_GUARD and e.kind == "receipt" and d.get("ok") is False and isinstance(d.get("why"), str) \
                and d["why"].startswith("no ") and d["why"].endswith(" to give") and type(d.get("to")) is int:
            src_n = _e154_event(events, e.parents[0] if e.parents else None, e.id)  # Engine 156 (P0-3a): talk about a
            what_n = d["why"][3:-8]  # handover just made is no give to refuse
            if src_n is not None and src_n.kind in ("mind_hands", "mind_interpret") and _STY.handed_lately(
                    events, e.id, e.actor, d["to"], what_n, e.tick - _STY.NARRATION_TICKS):
                out.append(f"event {e.id}: a typed give of {what_n} refused just after handing {d['to']} some: talk"
                           " about the handover, not a give")
        if e.kind == "receipt" and d.get("action") in ("give_food", "give_coin", "offer"):
            p0 = _e154_event(events, e.parents[0] if e.parents else None, e.id)
            if p0 is not None and p0.kind == "act" and p0.data.get("action") != d["action"]:
                out.append(f"event {e.id}: {d['action']} receipt cites mismatched act {p0.id} ({p0.data.get('action')})")
                continue
            if d["action"] == "offer" and (p0 is None or p0.kind not in ("act", "mind_interpret")):
                out.append(f"event {e.id}: offer receipt cites invalid parent {e.parents[:1]}")
                continue
            if p0 is not None and p0.kind in ("said", "possess", "release", "wake", "sleep",
                                              "activity", "arrive", "moved", "halt"):
                out.append(f"event {e.id}: {d['action']} receipt cites non-source event {p0.id} ({p0.kind})")
                continue
        if direct:
            said = _e154_event(events, e.parents[0] if len(e.parents) == 1 else None, e.id)
            if said is None or said.kind != "said" or type(d.get("line")) is not int or e.parents != [d["line"]] \
                    or said.tick != e.tick or said.actor != d.get("speaker") or said.data.get("with") != e.actor \
                    or d.get("listener") != e.actor or "move" in said.data:
                out.append(f"event {e.id}: unified reading without its typed line")
                continue
            a, t = (sim.state["agents"][i]["name"] for i in (said.actor, e.actor))
            world = sim.map["places"]
            deals = bool(talk["acts"] and talk["sayback"] and talk["buy"])
            failed = e.mind["finish_reason"] in ("error", "late", "length")
            read = None if failed else parse(e.mind["raw_output"], places(a, t, world), deals=deals,
                                             line=_e155_line(events, e))
            price = None
            if talk["buy"] and read and read["act"] == "asks" and buy_words(said.data["text"]):
                price = taps.price
                if price is None:
                    price = food_price(sim._year()["prices"], OPENING_FOOD, sim._day_need()) if sim._year() else FOOD_PRICE
            prices = None
            if deals:
                fp = taps.price if taps.price is not None else (
                    food_price(sim._year()["prices"], OPENING_FOOD, sim._day_need()) if sim._year() else FOOD_PRICE)
                gp = taps.good_prices or {g: sim._good_price(g) for g in (sim._goods() or {}).get("items", {})}
                prices = {"food": fp, **gp}
            if d.get("read") != (read or {}) or d.get("act") != (from_interpret(
                    read, a, t, world, price=price, prices=prices) or {}):
                out.append(f"event {e.id}: unified act differs from the reading or the price")
            continue
        if e.kind in READ_EVENTS:
            said = _e154_event(events, e.parents[0] if e.parents else None, e.id)
            try:
                parsed = json.loads(e.mind["raw_output"])
            except (ValueError, TypeError, RecursionError):
                parsed = None
            want = yesno_read(parsed) if e.kind == "mind_yesno" else hands_read(parsed) or {}
            ask = _e154_event(events, e.parents[1] if e.kind == "mind_yesno" and len(e.parents) > 1 else None, e.id)
            if said is None or said.kind != "said" or said.tick != e.tick or said.actor != d.get("with") \
                    or said.data.get("with") != e.actor or "move" in said.data or d.get("read") != want:
                out.append(f"event {e.id}: a reading that isn't of a typed line said to {e.actor} this tick, as replied")
            elif e.kind == "mind_yesno" and (ask is None or ask.kind != "ask" or ask.actor != e.actor
                                             or ask.data.get("to") != said.actor or type(d.get("ask")) is not int
                                             or d["ask"] != ask.id):
                out.append(f"event {e.id}: a yes-or-no reading without the ask it answers")
            continue
        m = _e154_event(events, e.parents[0] if e.kind == "receipt" and e.parents else None, e.id)
        if m is None or (m.kind not in READ_EVENTS and m.kind != "mind_interpret"):
            continue
        read, body, to = m.data.get("read"), m.data.get("with", m.data.get("speaker")), m.actor
        first = not any(x.kind == "receipt" and x.parents and x.parents[0] == m.id for x in events[m.id + 1:e.id])
        ok = first and e.actor == body and e.tick == m.tick and d.get("to", to) == to \
            and all(type(p) is int and 0 <= p < e.id for p in e.parents)
        if m.kind == "mind_yesno":
            ok = ok and d["action"] == {"yes": "agree", "no": "decline"}.get(read)
        else:
            gives = typed_gift(m)
            what, count = gives or (None, None)
            n = None if count in (None, "all") else int(count)
            have = _inv_at(inv_before, events, start, m.id, body, what, price_before=price_before) if count == "all" else None
            expected_action = GIVES.get(what) if what in GIVES else ("offer" if what in sim._counts() else None)
            if gives is None or d["action"] not in ({expected_action, "settle"} - {None}) or what in m.data.get("tapped", ()):
                ok = False
            elif d["ok"] and d["action"] == "settle":
                words = [events[p] for p in e.parents[1:] if type(p) is int and 0 <= p < e.id
                         and events[p].kind in ("kept", "mended")]
                word = words[0] if words else None
                handed = (_e155_moved(events, word) or {}) if word is not None else {}
                if _SD.OFFER_GIFT_SETTLES and word is not None:  # Engine 155: every word its handover settled
                    for w in words[1:]:
                        mw = _e155_moved(events, w)
                        handed = {k: handed.get(k, 0) + mw.get(k, 0) for k in {*handed, *mw}} if mw is not None \
                            and w.data.get("to") == to and all(type(v) is int for v in handed.values()) else {"?": 1}
                    gift = _e155_gift(events, e, words[-1])  # and the count's surplus, gifted past them
                    extra = gift.get(what, 0)
                    ok = ok and set(handed) == {what} and set(gift) <= {what} and type(handed[what]) is int \
                        and type(extra) is int and (n is None or handed[what] + extra == n) \
                        and (have is None or handed[what] + extra == have) and word.data.get("to") == to
                else:
                    ok = ok and word is not None and set(handed) == {what} and (n is None or handed[what] == n) \
                        and (have is None or handed[what] == have) and word.data.get("to") == to
            elif d["ok"] and d["action"] == "offer":
                later = any(x.kind in ("contract", "kept", "breach", "missed", "mended")
                            and {x.actor, x.data.get("to", x.data.get("with"))} == {body, to} for x in events[e.id + 1:])
                if later and taps is not None:
                    taps.skipped += 1
                deal = _e154_event(events, e.parents[1] if len(e.parents) >= 2 else None, e.id)
                handed = (deal.data.get("gives") or {}).get(what) if deal is not None else None
                ok = (ok and what not in GIVES and deal is not None and deal.kind == "deal"
                      and deal.data.get("move") == "offer" and deal.data.get("ok")
                      and deal.data.get("from") == body and deal.data.get("to") == to
                      and deal.data.get("gets") == {} and list(deal.data.get("gives", ())) == [what]
                      and type(handed) is int and handed >= 1 and (n is None or handed == n)
                      and (have is None or handed == have)
                      and (later or sim._settle_what(sim.state["agents"][body], to) != {what: handed}))
            elif d["ok"] and d["why"] == "paid":  # player symmetry: paid toward a debt; paid_violations holds it to
                ok = ok and d.get(what, 0) >= 1 and (n is None or d[what] == n) \
                    and (have is None or d[what] == have)  # settle's rule, from the log
            elif d["ok"]:
                later = any(x.kind in ("contract", "kept", "breach", "missed", "mended")
                            and {x.actor, x.data.get("to", x.data.get("with"))} == {body, to} for x in events[e.id + 1:])
                if later and taps is not None:
                    taps.skipped += 1
                ok = ok and d.get(what, 0) >= 1 and (n is None or d[what] == n) \
                    and (have is None or d[what] == have) \
                    and (later or sim._settle_what(sim.state["agents"][body], to) != {what: d[what]})
        if not ok:
            out.append(f"event {e.id}: {d['action']} sent by reading {m.id}, which read {read}")
    if gift_readings:
        receipt_srcs = {x.parents[0] for x in events[start:] if x.kind == "receipt"
                        and x.parents and type(x.parents[0]) is int}
        unheld_srcs = {p for x in events[start:] if x.kind == "unheld"
                       for p in x.parents if type(p) is int}
        for gm in gift_readings:
            if gm.id not in receipt_srcs and gm.id not in unheld_srcs and not _e156_gift_unsent(
                    events, gm, inv_before, start, price_before):
                out.append(f"event {gm.id}: typed gift reading has no receipt or unheld")
    deals_on = bool(talk["acts"] and talk["sayback"] and talk["buy"])
    for line, rs in lines.items():
        pair_ok = (deals_on and len(rs) == 2 and rs[0].kind == "mind_yesno"
                   and rs[0].data.get("read") == YESNO_VALUES[2] and len(rs[0].parents) > 1
                   and type(rs[0].parents[1]) is int and 0 <= rs[0].parents[1] < rs[0].id
                   and events[rs[0].parents[1]].data.get("action") in ("trade", "sell_to", DEAL_QUOTE)
                   and rs[1].kind == "mind_interpret" and rs[1].data.get("attempt") == INTERPRET_LINE)
        if len(rs) != 1 and not pair_ok:
            out.append(f"event {line}: expected one reading, got {len(rs)}")
    if taps is not None:  # refused-gift memory (Steering 2026-12-12 00:23Z): a `said` claim says what its line's
        for a in sim.state["agents"]:  # refused gift came to, in every holder's hands, and no other says anything
            for c in a.get("claims", ()):
                if c["k"] == "said" and c["x"] != taps.refused.get(c["origin"], ""):
                    out.append(f"agent {a['id']} holds a claim of line {c['origin']} saying {c['x']!r}")
    return out


def log_violations(events: list[Event], start: int = 0) -> list[str]:
    """Ids dense from 0, known origins, parents earlier than the event, ticks non-decreasing."""
    out = []
    for i in range(start, len(events)):
        e = events[i]
        if e.id != i:
            out.append(f"event {i} has id {e.id}")
        if e.origin not in ORIGINS:
            out.append(f"event {i} origin {e.origin}")
        if not all(type(p) is int and 0 <= p < e.id for p in e.parents):
            out.append(f"event {i} parents {e.parents}")
        if i and events[i - 1].tick > e.tick:
            out.append(f"event {i} tick {e.tick} after {events[i - 1].tick}")
    return out


def goods_totals(sim: Sim) -> dict:
    """economy-1: by good, the units the village holds (asiimov/goods.py: every row, whether or not the world has it).
    Engine 158 (F-C): with the village shelf's (state["store"], beside the granary's food), so a shelf buy is a move
    and a draw from it is the `spent` that burns or doses it."""
    stall = sim.state.get("goods_stall", {})  # step 3a: and what the goods stall holds
    store = sim.state.get("store", {})
    return {g: sum(a["inv"].get(g, 0) for a in sim.state["agents"]) + stall.get(g, {}).get("stock", 0)
            + store.get(g, 0) for g in GOODS}


def goods_violations(sim: Sim) -> list[str]:
    """economy-1: in a world with goods everyone holds a count of each of the world's goods, never under 0, and of
    no other; in a world without, nobody holds any."""
    items = (sim._goods() or {}).get("items", {})
    out = []
    for a in sim.state["agents"]:
        held = {g: a["inv"][g] for g in GOODS if g in a["inv"]}
        if set(held) != set(items) or not all(type(n) is int and n >= 0 for n in held.values()):
            out.append(f"agent {a['id']} goods {held}")
    return out


def wear_violations(sim: Sim, before: dict, new: list[Event]) -> list[str]:
    """step 3a: the wear on the tool each villager has in hand, against what it was as the tick began (`before`, by
    villager and good) and the tick's events. Wear is carried on a good that wears (by whoever did its work: a held body of any trade may), from 0 to
    just under what one lasts; in a tick it stays, or grows by one unit's effort (a bench's, or a source's), or a
    `spent` on "worn" by its holder takes it back to 0, and no such event comes without that. A world without the
    key carries none."""
    cfg = sim._goods() or {}
    wear, out = cfg.get("wear", {}), []
    efforts = {EFFORT} | {row["effort"] for row in cfg.get("work", {}).get("sources", {}).values()}
    broke = {(e.actor, g) for e in new if e.kind == "spent" and e.data.get("on") == "worn" for g in e.data["goods"]}
    for a in sim.state["agents"]:
        for g, worn in sorted(a.get("wear", {}).items()):
            was, row = before.get((a["id"], g), 0), wear.get(g)
            ok = (row is not None and type(worn) is int
                  and 0 <= worn < row["lasts"] * EFFORT
                  and (worn == 0 and any(was + x >= row["lasts"] * EFFORT for x in efforts) if (a["id"], g) in broke
                       else worn - was in efforts | {0}))
            if not ok:
                out.append(f"agent {a['id']} wear on {g}: {was} to {worn}")
        out += [f"agent {a['id']}: {g} worn through with no wear on it" for i, g in sorted(broke)
                if i == a["id"] and g not in a.get("wear", {})]
    return out


def source_violations(sim: Sim) -> list[str]:
    """make-work-real: a world with the work key has its sources, each on its own tile of its kind's place, a kind
    with a stock holding from 0 to its `stock`, with no more bodies at work on it than its `room`; a world without
    has none."""
    work = (sim._goods() or {}).get("work")
    ls = sim.state.get("sources", {}).get("list")
    if not work:
        return [] if ls is None else ["sources in a world without the work key"]
    if ls is None:
        return ["a world with the work key and no sources"]
    out, tiles = [], set()
    for i, r in enumerate(ls):
        row = work["sources"].get(r.get("kind"))
        ok = (row is not None and r["id"] == i and place_at(sim.map, r["at"]) == row["place"] and tuple(r["at"]) not in tiles
              and ("stock" in r) == ("good" in row) and ("stock" not in r or type(r["stock"]) is int and 0 <= r["stock"] <= row["stock"])
              and len(r.get("by", [])) <= row["room"] and len({i for i, _ in r.get("by", [])}) == len(r.get("by", [])))
        tiles.add(tuple(r["at"]))
        if not ok:
            out.append(f"source {r}")
    return out


def source_log_violations(events: list[Event], start: int = 0, stocks: dict | None = None,
                          took: dict | None = None) -> list[str]:
    """make-work-real, from the log alone: the one `sources` event follows genesis and lists every source; a `made`
    that names a source is of its kind's good, from 1 to its `gives` and no more than the source then holds, and
    takes them from it; a `regrew` at dawn gives each source it names its kind's `regrow`, up to its `stock`; a
    `produce` that names a source is of food, at a kind with no stock. `stocks`: what each source held as `start`
    began (the Checker's); without it they are followed from the log's first event. Step 5a, in a world with side
    work: a `took_up` names a source and a `left` the one its body took up last; a `made` or `produce` that names a
    source is by a body whose last `took_up` named it. `took`: the source each body had taken up as `start` began
    (the Checker's). Engine 157 (P1-1): a `produce` "for" another is the player's work_at that named them, at its
    source; and a give of food (an ok give_food receipt, "gave") cites, of all produce, exactly the giver's work "for"
    the receiver that day, oldest first (Talk._give, Work._worked_for_cite)."""
    goods = (events[0].data["population"].get("stakes", {}).get("goods") or {}) if events else {}
    work, side = goods.get("work"), bool(goods.get("side"))
    out = []
    if not work:
        return [f"event {e.id}: {e.kind} in a world without the work key" for e in events[start:]
                if e.kind in ("sources", "regrew", "took_up", "left") or e.kind in ("made", "produce") and "source" in e.data]
    if len(events) > 1 and events[1].kind != "sources":
        return ["no sources event after genesis"]
    kinds = {r["id"]: r["kind"] for r in events[1].data["sources"]} if len(events) > 1 else {}
    held = dict(stocks) if stocks is not None else {r["id"]: r.get("stock") for r in events[1].data["sources"]} if len(events) > 1 else {}
    took = dict(took) if took is not None else {}
    for e in events[2 if stocks is None else max(2, start):]:
        d, bad = e.data, []
        if e.kind in ("took_up", "left") and not side:
            bad.append(f"event {e.id}: {e.kind} in a world without side work")
        elif e.kind == "took_up":
            if d.get("source") not in kinds:
                bad.append(f"event {e.id}: took_up {d}")
            took[e.actor] = d.get("source")
        elif e.kind == "left":
            if took.pop(e.actor, None) != d.get("source"):
                bad.append(f"event {e.id}: left {d}, not the source it took up")
        if side and e.kind in ("made", "produce") and "source" in d and took.get(e.actor) != d["source"]:
            bad.append(f"event {e.id}: {e.kind} at source {d['source']} by {e.actor}, who took up {took.get(e.actor)}")
        if e.kind == "receipt" and d.get("as") == "work_at":  # Engine 156 (P0-5): the player's `work` beside a source
            act = events[e.parents[0]] if e.parents and type(e.parents[0]) is int and 0 <= e.parents[0] < e.id else None
            if not _SP.WORK_HERE or act is None or act.kind != "act" or act.origin != "player" or act.actor != e.actor \
                    or act.data.get("action") != "work" or d.get("action") != "work" or d.get("source") not in kinds \
                    or d.get("kind") != kinds[d["source"]] or (d.get("ok") and d.get("why") != "started"):
                bad.append(f"event {e.id}: a `work` resolved as work_at that isn't the player's work beside a source")
        if e.kind == "sources":
            bad.append(f"event {e.id}: a second sources event")
        elif e.kind == "regrew":
            for sid, now in d["sources"].items():
                row = work["sources"].get(kinds.get(int(sid)))
                was = held.get(int(sid))
                if row is None or was is None or now != min(row["stock"], was + row["regrow"]) or now <= was:
                    bad.append(f"event {e.id}: regrew {sid} to {now} from {was}")
                else:
                    held[int(sid)] = now
        elif e.kind == "made" and "source" in d:
            row = work["sources"].get(kinds.get(d["source"]))
            (g, n), = d["goods"].items()
            if row is None or row.get("good") != g or not 1 <= n <= min(row["gives"], held[d["source"]]):
                bad.append(f"event {e.id}: made {d} at a source holding {held.get(d['source'])}")
            else:
                held[d["source"]] -= n
        elif e.kind == "produce" and "source" in d:
            row = work["sources"].get(kinds.get(d["source"]))
            if row is None or "good" in row or "food" not in d:
                bad.append(f"event {e.id}: produce {d}")
            elif "for" in d:  # Engine 157 (P1-1): food worked for another, on the player's work_at that named them
                act = _e154_event(events, e.parents[0] if len(e.parents) == 1 else None, e.id)
                if act is None or act.kind != "act" or act.origin != "player" or act.actor != e.actor \
                        or act.data.get("action") != "work_at" or act.data.get("for") != d["for"] \
                        or act.data.get("source") != d["source"] or d["for"] == e.actor \
                        or set(d) != {"food", "source", "for"}:
                    bad.append(f"event {e.id}: produce {d} for someone that its work_at {e.parents} didn't name")
        elif e.kind == "receipt" and d.get("action") == "give_food" and d.get("ok") and d.get("why") == "gave" \
                and e.id >= start:  # Engine 157 (lane I, Talk._give): food handed to the one it was worked for
            day, due, i = e.tick // TICKS_PER_DAY, [], e.id - 1  # today cites each `produce` of that work, oldest first
            while i >= 0 and events[i].tick // TICKS_PER_DAY == day:
                x = events[i]
                if x.kind == "produce" and x.actor == e.actor and x.data.get("for") == d.get("to"):
                    due.append(i)
                i -= 1
            cited = [i for i in e.parents if type(i) is int and 0 <= i < e.id and events[i].kind == "produce"]
            if cited != due[::-1]:
                bad.append(f"event {e.id}: a give of food cites work {cited}, not the day's work for them {due[::-1]}")
        if e.id >= start:
            out += bad
    return out


STALL_BUYS = ("stall_buy", "buy_at_stall")  # receipts of a buy at the goods stall: a villager's by rule, the player's
STALL_SELLS = ("sell_at_stall",)            # the player's sale to it (a maker's own is a `sell_good` event)


def goods_log_violations(events: list[Event], start: int = 0, prices: dict | None = None,
                         stocks: dict | None = None) -> list[str]:
    """economy-1: a `made` is the maker's own, of the one good its trade makes; a `spent` is one unit, on a working
    day or a sickness; a supply buy's receipt carries at least one unit of the seller's good at its price, and
    the player's buy_good (step 2) exactly one. Step 3a, in a world with a goods stall, each good's price and the
    stall's stock of it are followed through the log: a price is the one its latest `good_price` event set, which
    is the ladder's for the stock the stall then held (goods.stall_price, within STALL_STEPS above the posted
    price); a buy at the stall (`stall_buy`, the player's `buy_at_stall` of exactly one unit) names nobody, pays
    that price a unit and takes no more than the stall holds; a sale to the stall (`sell_good`, the player's
    `sell_at_stall`) is of one unit, never past the stall's cap, and pays goods.stall_pays: one coin less than the
    ladder asks for the stock the stall then holds, never more than the price in force less one, never under one.
    So the stall never pays for a unit more than it then asks for it (Steering 2026-12-10 02:35Z). `prices` and
    `stocks`: those in force and held from `start` on (the Checker's, a tick's; a test's after it set a stall by
    hand); without them both are followed from the log's first event. Engine 158 (F-C): a shelf buy (`store_in` of
    a good) takes from 1 unit to what the stall holds, at the price in force; a `spent` on "hearth" is one wood."""
    pop = events[0].data["population"]
    cfg, roles = pop.get("stakes", {}).get("goods"), [a["role"] for a in pop["agents"]]
    stall = bool(cfg) and "stall" in cfg
    items = (cfg or {}).get("items", {})
    caps = {g: stall_cap(cfg, roles, g) for g in items} if stall else {}
    from_source = {row["good"] for row in (cfg or {}).get("work", {}).get("sources", {}).values() if "good" in row}
    wear = (cfg or {}).get("wear", {})  # step 3a: goods that wear, and what each is made of
    kinds = (cfg or {}).get("work", {}).get("sources", {})  # each source's trade, from the `sources` event after genesis
    src_job = {r["id"]: kinds[r["kind"]]["job"] for r in events[1].data["sources"]} \
        if kinds and len(events) > 1 and events[1].kind == "sources" else {}
    made_of = {}  # by the maker's trade and what is taken: the counts a unit of one of its goods takes (step 3b: a
    for g, row in wear.items():  # trade may make more than one)
        for m, n in row["takes"].items():
            made_of.setdefault(items[g]["maker"], {}).setdefault(m, set()).add(n)
    taken = {}  # by maker: what its `spent` events on "made" have taken toward the unit its next `made` makes
    given = prices is not None
    assert not stall or given == (stocks is not None), "in a stall world prices and stocks go together"
    price = dict(prices) if given else {g: row["price"] for g, row in items.items()}
    stock = dict(stocks) if stocks is not None else {g: day for g, (_, day) in caps.items()}
    out = []
    for e in events[start if given else 0:]:
        d, bad = e.data, []
        if e.kind == "store_in" and stall:  # Engine 158 (F-C): the chest's shelf buy takes its units off the stall
            for g in items:
                if g in d:
                    n = d[g] if type(d[g]) is int else 0
                    if not 1 <= n <= stock[g] or d.get("coin") != n * price[g]:
                        bad.append(f"event {e.id}: shelf buy {d} (stall {stock[g]}, price {price[g]})")
                    stock[g] -= n
        if e.kind == "good_price":
            row = items.get(d["good"]) if stall else None
            if row is None or d["was"] != price[d["good"]] or d["price"] == d["was"] \
                    or not row["price"] <= d["price"] <= row["price"] + STALL_STEPS \
                    or d.get("stock") != stock[d["good"]] \
                    or d["price"] != stall_price(row, stock[d["good"]], caps[d["good"]][1]):
                bad.append(f"event {e.id}: good_price {d}")
            if row is not None:
                price[d["good"]] = d["price"]
        if e.kind == "purse":
            bad += _purse_bad(e, events, cfg, pop["agents"], price)
        if e.kind == "receipt" and d.get("action") in CHOSEN_ACTS:  # choose-1: a mind's own act, re-derived
            bad += _chosen_bad(e, cfg, pop, price)
            if e.id >= start:
                out += bad
            continue
        buy = e.kind == "receipt" and d.get("action") in ("trade", "buy_good")
        at_stall = e.kind == "receipt" and d.get("action") in STALL_BUYS + STALL_SELLS
        sale = e.kind == "sell_good"
        goods = d.get("goods") if e.kind in ("made", "spent") or buy or sale or (at_stall and d["ok"]) else None
        if e.kind == "receipt" and goods is None:
            if cfg and (buy or at_stall) and d["ok"]:
                bad.append(f"event {e.id}: a supply buy that moved no good")
        elif goods is None:
            pass
        elif not cfg or not (isinstance(goods, dict) and len(goods) == 1) or ((sale or at_stall) and not stall):
            bad.append(f"event {e.id}: {e.kind} {d}")
        else:
            (g, n), = goods.items()
            row = items.get(g)
            if row is None or type(n) is not int or n < 1:
                bad.append(f"event {e.id}: {e.kind} {d}")
            elif e.kind == "made" and "source" in d:
                pass  # make-work-real: a unit a source gave, by whoever worked it (source_log_violations)
            elif e.kind == "made":
                if roles[e.actor] != row["maker"] or n != 1 or g in from_source:
                    bad.append(f"event {e.id}: made {d} by a {roles[e.actor]}")
                if taken.pop(e.actor, {}) != wear.get(g, {}).get("takes", {}):  # step 3a: made of what it takes
                    bad.append(f"event {e.id}: made {d} without what it is made of")
            elif e.kind == "spent" and d.get("on") == "hearth":  # Engine 158 (F-C): a winter night's wood, its
                if g != "wood" or n != 1:  # payer and night held to the rule in keyed_violations (_hearth_violations)
                    bad.append(f"event {e.id}: spent {d}")
            elif e.kind == "spent" and d.get("on") == "made":  # step 3a: into a unit its maker makes next
                if n not in made_of.get(roles[e.actor], {}).get(g, ()) or g in taken.get(e.actor, {}):
                    bad.append(f"event {e.id}: spent {d} by a {roles[e.actor]}")
                else:
                    taken.setdefault(e.actor, {})[g] = n
            elif e.kind == "spent" and d.get("on") == "worn":  # step 3a: a tool worn through by the work it is for:
                # its holder's own trade's, or the work at the source the event names (a held body of another trade)
                by = src_job.get(d["source"]) if "source" in d else roles[e.actor]
                if n != 1 or g not in wear or by not in row["users"]:
                    bad.append(f"event {e.id}: spent {d} by a {roles[e.actor]}")
            elif e.kind == "spent":
                if n != 1 or d.get("on") != row["use"] or (d["on"] == "work" and (
                        g in wear or g in made_of.get(roles[e.actor], {}))):  # neither is a day's stamp any more
                    bad.append(f"event {e.id}: spent {d}")
            elif sale or d.get("action") in STALL_SELLS:  # one unit, for what the stall pays at the stock it holds
                if n != 1 or "to" in d or stock[g] >= caps[g][0] \
                        or d.get("coin") != stall_pays(row, price[g], stock[g], caps[g][1]):
                    bad.append(f"event {e.id}: sale to the stall {d}")
                stock[g] += n
            elif at_stall:
                if d.get("coin") != n * price[g] or "to" in d or n > stock[g] or (d["action"] != "stall_buy" and n != 1):
                    bad.append(f"event {e.id}: stall buy {d}")
                stock[g] -= n
            elif not (d["ok"] and roles[d["to"]] == row["maker"] and d.get("coin") == n * price[g]
                      and (d["action"] == "trade" or n == 1)):
                bad.append(f"event {e.id}: supply buy {d}")
        if e.id >= start:
            out += bad
    out += [f"agent {i}: took {t} for a unit it never made" for i, t in sorted(taken.items())]
    return out + held_sell_violations(events, start if given else 0)


def held_sell_violations(events: list[Event], start: int = 0) -> list[str]:
    """Engine 157 (P1-4, sim_economy.HELD_NO_AUTOSELL; Sim._farmer_sells, _do_sell_food), from the log alone: food a
    body a player held as the sale was logged sells only by the player's own word. A `sell` that cites a player's
    `sell_food` act first is that act's body's, held by the player as it sold, of the count the act named where it
    named one, and the act's ok receipt carries the same food; with the rule's sale off for a held body, every other
    `sell` is a body's no player held. (Where the seam is off, the rule sells a held farmer's surplus as before.)"""
    from . import sim_economy as _SE
    out = []
    held = _body_at(events, start, lambda e: e.kind == "sell")
    sold: dict = {}
    for e in events[start:]:
        if e.kind == "sell":
            act = _e154_event(events, e.parents[0], e.id) if e.parents else None
            if act is not None and act.kind == "act" and act.data.get("action") == "sell_food":
                if act.origin != "player" or act.actor != e.actor or held.get(e.id) != e.actor or act.id in sold \
                        or act.data.get("count", e.data["food"]) != e.data["food"]:
                    out.append(f"event {e.id}: a sale on {act.id}'s sell_food that isn't that body's own: {e.data}")
                sold[act.id] = e.data["food"]
            elif _SE.HELD_NO_AUTOSELL and held.get(e.id) == e.actor:
                out.append(f"event {e.id}: the rule sold food from a body a player held: {e.data}")
        elif e.kind == "receipt" and e.data.get("action") == "sell_food" and e.data.get("ok"):
            act = e.parents[0] if e.parents else None
            if sold.get(act, -1) != e.data.get("food") and not any(
                    x.kind == "sell" and x.parents[:1] == [act] and x.data["food"] == e.data.get("food")
                    for x in events[act + 1 if type(act) is int else e.id:e.id]):
                out.append(f"event {e.id}: a sell_food receipt with no sale of its food: {e.data}")
    return out


CHOSEN_ACTS = ("haggle", "barter", "kin_good")  # choose-1 receipts (sim_choose.Choose._choose_settle)


def _chosen_bad(e: Event, cfg: dict | None, pop: dict, price: dict) -> list[str]:
    """choose-1: a haggle, barter or ask of kin for a good, from what its receipt carries. Only a world whose goods
    hold `choose` writes one. Every one names whom it went to and carries its roll and limit, settled by the roll
    (a yes under the limit, a no at or over it, or no good to give). haggle: the maker of one good sells 1 unit for
    the price in force less one, never under 1 coin; barter: the maker takes 1 food for 1 unit, no coin; kin_good:
    one of the buyer's own family gives 1 unit, no coin, no food."""
    d, who = e.data, f"event {e.id}: {e.data.get('action')}"
    if not cfg or "choose" not in cfg:
        return [f"{who} {d} in a world without choose"]
    agents = pop["agents"]
    b = d.get("to")
    if not (type(b) is int and 0 <= b < len(agents)) or b == e.actor:
        return [f"{who} names nobody: {d}"]
    if d["ok"] is False:
        if "roll" not in d:  # failed before any ask: the seller or the kin had none, or the asker couldn't pay
            if d["why"] == "busy":  # an ask of kin whose body the player took on the way: no roll, nothing moves
                return [] if d["action"] == "kin_good" and "goods" not in d else [f"{who} {d}"]
            return [] if d["why"] in ("none to sell", "no coin", "no food to give") else [f"{who} {d}"]
        return [] if d["roll"] >= d["limit"] else [f"{who} refused under its limit: {d}"]
    goods = d.get("goods")
    if not (isinstance(goods, dict) and len(goods) == 1 and list(goods.values()) == [1]) or d.get("roll", 1000) >= d.get("limit", 0):
        return [f"{who} {d}"]
    (g, _), = goods.items()
    row = cfg["items"].get(g)
    if row is None:
        return [f"{who} of a good the world has not: {d}"]
    if d["action"] == "kin_good":
        ok = agents[b]["family"] == agents[e.actor]["family"] and "coin" not in d and "food" not in d
    elif d["action"] == "haggle":
        ok = agents[b]["role"] == row["maker"] and d.get("coin") == max(1, price[g] - 1) and "food" not in d
    else:
        ok = agents[b]["role"] == row["maker"] and d.get("food") == 1 and "coin" not in d
    return [] if ok else [f"{who} {d}"]


def _purse_bad(e: Event, events: list[Event], cfg: dict | None, agents: list, price: dict) -> list[str]:
    """economy-1 step 3b: a `purse` event re-derived from what it carries and the log around it. Only a world whose
    goods hold `purse` writes one. The buyer and everyone in `house` are one family, none of them a child, the buyer
    not among them; the sum is the good's price in force less what the buyer held (`had`), and more than nothing;
    the giver is the one of `house` carrying the most coin, ties by id, among those who keep `keep` after it; and
    the very next event is the buyer's own buy of one unit of that good at that price, at a maker or at the stall,
    which cites it. That `keep` is the meal's price in force is the Checker's to see (it holds the tick's price)."""
    d, who = e.data, f"event {e.id}: purse"
    if not cfg or "purse" not in cfg or d.get("good") not in cfg["items"]:
        return [f"{who} {d} in a world without it"]
    out, fam = [], agents[e.actor]["family"]
    house = d.get("house")
    if not (isinstance(house, list) and house and all(isinstance(h, list) and len(h) == 2 for h in house)) \
            or len({h[0] for h in house}) != len(house) \
            or any(h[0] == e.actor or agents[h[0]]["family"] != fam or agents[h[0]]["role"] == "child" for h in house):
        return [f"{who} house {house}"]
    if d["coin"] < 1 or d["had"] < 0 or d["coin"] != price[d["good"]] - d["had"]:
        out.append(f"{who} of {d['coin']} coin for {d['good']} at {price[d['good']]}, the buyer holding {d['had']}")
    able = [(coin, -i) for i, coin in house if coin >= d["coin"] + d["keep"]]
    if d["keep"] < 1 or not able or -max(able)[1] != d["from"]:
        out.append(f"{who} from {d['from']}, of a house holding {house} that keeps {d['keep']}")
    nxt = events[e.id + 1] if e.id + 1 < len(events) else None
    if not (nxt is not None and nxt.kind == "receipt" and nxt.actor == e.actor and nxt.data["ok"]
            and nxt.data["action"] in ("trade", "stall_buy") and nxt.data.get("goods") == {d["good"]: 1}
            and nxt.data.get("coin") == price[d["good"]] and e.id in nxt.parents):
        out.append(f"{who} with no buy of one {d['good']} after it")
    return out


def totals(sim: Sim) -> tuple[int, int]:
    """Food (everyone's, the stall's and, Engine 157 K1, the village granary's) and coin (everyone's)."""
    ag = sim.state["agents"]
    return (sum(a["inv"]["food"] for a in ag) + sim.state["market_food"] + sim.state.get("store", {}).get("food", 0),
            sum(a["inv"]["coin"] for a in ag))


def on_duty(sim: Sim) -> list[int]:
    """Engine 157 K3 (blueprint §2.9 #6): the traders a meal sold pays, as the plan words it and written out here
    rather than read from the engine's predicate (Economy._on_duty): role trader, awake, at the market, not walking,
    at work, in its own hours. Read from the state before the step (Checker.before)."""
    return [a["id"] for a in sim.state["agents"] if a["role"] == "trader" and not a["asleep"]
            and a["place"] == "market" and a["route"] is None and a["activity"] == "work" and sim._own_hours(a)]


def claim_origin(events: list[Event], eid: int, x: int) -> Event | None:
    """The event a claim `x` took up in relay event `eid` (a `talk` that passed it, its `claims`; or a `told`) began
    at, followed back through each hop's relay event to the first-hand claim's own event, from the log alone: what
    the holder still keeps (at most the relay stake's `keep` claims) is not needed. None where the log doesn't give
    one."""
    for _ in range(64):
        e = _e154_event(events, eid, len(events))
        if e is None:
            return None
        if e.kind == "talk":
            cid = next((c for who, c in e.data.get("claims", ()) if who == x), None)
            passer = e.data.get("with") if e.actor == x else e.actor
        elif e.kind == "told":
            cid, passer = (e.data.get("claim"), e.actor) if e.data.get("to") == x else (None, None)
        else:
            return e  # a first-hand claim's id is its origin
        if type(cid) is not int or not 0 <= cid < e.id:
            return None
        eid, x = cid, passer
    return None


def standing_violations(sim: Sim, n0: int) -> list[str]:
    """Engine 157 K2 (--standing; Contracts._heard_kept, _vouched, _unkept), from the state and the tick's events: no
    villager holds both that someone kept their word (kept:p) and that they broke it (broke:p); each kept:p taken this
    tick has as its cause the relay event that passed it a claim which began at a `kept` by p (followed back through
    the log: claim_origin); only a world with the stake holds one; and a plea or an offer's decision vouched up
    (`vouch` 1) was weighed by one who held kept:p and neither broke:p nor late:p, unless one of those came later in
    the tick."""
    st, events, out = sim.state, sim.events, []
    on = st.get("stakes", {}).get("standing") is not None
    for x in st["agents"]:
        b, causes = x["beliefs"], x["belief_causes"]
        for key in b:
            if not key.startswith("kept:"):
                continue
            p = key[5:]
            if not on:
                out.append(f"agent {x['id']}: {key} in a world without standing")
            elif f"broke:{p}" in b:
                out.append(f"agent {x['id']}: holds both {key} and broke:{p}")
            elif type(causes.get(key)) is int and causes[key] >= n0:
                src = _e154_event(events, causes[key], len(events))
                o = claim_origin(events, src.id, x["id"]) if src is not None and src.kind in ("talk", "told") else None
                if o is None or o.kind != "kept" or str(o.actor) != p:
                    out.append(f"agent {x['id']}: {key} from {causes[key]}, which passed no word {p} kept")
    for e in events[n0:]:
        if e.data.get("vouch") is None or e.kind not in ("plea", "decided"):
            continue
        lender, p = (e.data.get("to"), e.actor) if e.kind == "plea" else (e.actor, e.data.get("with"))
        y = st["agents"][lender] if type(lender) is int and 0 <= lender < len(st["agents"]) else None
        b, causes = (y["beliefs"], y["belief_causes"]) if y is not None else ({}, {})
        later = any(type(causes.get(f"{w}:{p}")) is int and causes[f"{w}:{p}"] >= e.id for w in ("broke", "late"))
        if not on or e.data["vouch"] != 1 or y is None or not later and not (
                f"kept:{p}" in b and f"broke:{p}" not in b and f"late:{p}" not in b):
            out.append(f"event {e.id}: a {e.kind} vouched for {p} by {lender}, who doesn't hold that they keep their word")
    return out


def keyed_violations(sim: Sim, new: list[Event], k: dict) -> list[str]:
    """Engine 157's three keys, per event (blueprint §2.3, §2.5; the rules tests/keyed_ledger.py held until lane I):
    `k` is what Checker.before read as the tick opened (tick, price, stall, cap, store, chest, duty). civic (K1): a
    `store_in` only at the day's last tick on a night the stall rots, buying what would rot, as much as the granary
    has room for and the chest can pay above its float, at the price in force, the stall, granary and chest moved by
    it alone; a `store_out` is a child's or an elder's meal ("kin", eaten at once: one `eat` {"granary": 1} citing it)
    or a failed "no stock" buy's alms ("alms", in the alms stake's count for the day), the granary followed event by
    event; the watch's wage comes from the chest (`produce` "from" "chest", never over WORK_WAGE, a "chest short"
    receipt for what it couldn't pay), and no guard's wage is minted beside it; alms never take the chest under its
    float; the chest's upkeep is spent "for" "upkeep" exactly where civic is on. market (K3): no trader's wage, and
    each meal sold pays the stake's commission to the traders on duty as the tick opened, the buyer aside, split
    evenly with the remainder to the lowest ids, in one `commission` citing the buy. The chest gift (give_chest, the
    key civic's `gift`): the player's act at the plaza, its count of coin into the chest or of food into the granary,
    its receipt citing it. Engine 158 (F-C): the hearth stake's events (the shelf's `store_in` and `store_out` of wood
    and remedies, a `spent` on "hearth", `cold`, the healers' stipend) are _hearth_violations'."""
    st, out = sim.state, []
    stakes = st.get("stakes", {})
    civic, market = stakes.get("civic"), stakes.get("market")
    tick = k["tick"]
    day = tick // TICKS_PER_DAY
    stall, store = k["stall"], k["store"]
    target = sim._granary_target() if civic is not None else 0
    by_id = {e.id: e for e in new}

    def ev(i):
        return by_id.get(i) or (sim.events[i] if type(i) is int and 0 <= i < len(sim.events) else None)
    for e in new:
        d = e.data
        if e.kind == "sell":
            stall += d["food"]
        elif e.kind in ("spoil", "blight"):
            stall -= d["market_food_lost"]
        elif e.kind == "receipt" and d["action"] == "buy_food" and d["ok"]:
            stall -= d.get("food", 0)
        if e.kind in ("store_in", "store_out") and "food" not in d:
            pass  # Engine 158 (F-C): the village shelf's wood and remedies (_hearth_violations)
        elif e.kind == "store_in":
            rot, room = stall - k["cap"], target - store
            paid_from = d.get("chest", 0) + d.get("coin", 0)
            if civic is None or tick % TICKS_PER_DAY != TICKS_PER_DAY - 1 or sim._winter(day) or sim._winter(day + 1):
                out.append(f"event {e.id}: store_in off a night the stall rots, or without civic")
            elif set(d) != {"food", "coin", "price", "rot", "room", "chest", "store"} or e.actor is not None \
                    or e.origin != "rule" or d["price"] != k["price"] or d["coin"] != d["food"] * k["price"] \
                    or (d["rot"], d["room"]) != (rot, room) \
                    or d["food"] != min(rot, room, max(0, paid_from - civic["float"]) // k["price"]) or d["food"] <= 0 \
                    or d["chest"] < civic["float"] or d["store"] != store + d["food"]:
                out.append(f"event {e.id}: store_in {d} (price {k['price']}, rot {rot}, room {room}, float {civic['float']})")
            stall -= d.get("food", 0)
            store += d.get("food", 0)
        elif e.kind == "store_out":
            store -= d.get("food", 0)
            if civic is None or d.get("food") != 1 or d.get("store") != store or store < 0:
                out.append(f"event {e.id}: store_out {d} (granary {store})")
            elif d["why"] == "kin":
                nxt = [x for x in new if x.kind == "eat" and x.parents == [e.id]]
                if st["agents"][e.actor]["role"] not in ("child", "elder") or e.parents or len(nxt) != 1 \
                        or nxt[0].data != {"granary": 1} or nxt[0].actor != e.actor or not civic["granary"]["kin"]:
                    out.append(f"event {e.id}: kin draw {d} parents {e.parents}")
            elif d["why"] == "alms":
                r = ev(e.parents[0]) if len(e.parents) == 1 else None
                got = st.get("alms", {}).get(str(e.actor), [None, 0])
                if r is None or r.kind != "receipt" or r.data["action"] != "buy_food" or r.data["ok"] \
                        or r.data["why"] != "no stock" or r.actor != e.actor or not civic["granary"]["alms"] \
                        or got[0] != day or got[1] > stakes.get("alms", {}).get("per_day", 0):
                    out.append(f"event {e.id}: food alms {d} cites {e.parents} (alms today {got})")
            else:
                out.append(f"event {e.id}: store_out why {d.get('why')!r}")
        elif e.kind == "eat" and "granary" in d and not (
                d == {"granary": 1} and len(e.parents) == 1 and (src := ev(e.parents[0])) is not None
                and src.kind == "store_out" and src.data.get("why") == "kin" and src.actor == e.actor):
            out.append(f"event {e.id}: a meal from the granary that no kin draw gave")
        elif e.kind == "produce" and "coin" in d:
            role = st["agents"][e.actor]["role"]
            if market is not None and role == "trader":
                out.append(f"event {e.id}: a trader's wage under market")
            if d.get("from") == "chest" and d.get("for") == "healer":
                pass  # Engine 158 (F-C): a healer's stipend (_hearth_violations)
            elif d.get("from") == "chest":
                shorts = [x for x in new if x.kind == "receipt" and x.data["action"] == "watch" and x.parents == [e.id]]
                want = 1 if d["coin"] < WORK_WAGE else 0
                if civic is None or not civic["watch"] or role != "guard" or not 0 <= d["coin"] <= WORK_WAGE \
                        or len(shorts) != want or (want and shorts[0].data != {
                            "action": "watch", "ok": False, "why": "chest short", "short": WORK_WAGE - d["coin"]}):
                    out.append(f"event {e.id}: watch pay {d} ({role}), short receipts {len(shorts)}")
            elif civic is not None and civic["watch"] and role == "guard":
                out.append(f"event {e.id}: a guard's wage minted under civic")
        elif e.kind == "receipt" and d["action"] == "watch" and not (
                civic is not None and not d["ok"] and d["why"] == "chest short" and len(e.parents) == 1
                and (w := ev(e.parents[0])) is not None and w.kind == "produce" and w.data.get("from") == "chest"):
            out.append(f"event {e.id}: a watch receipt {d} that no short wage gave")
        elif e.kind == "alms" and civic is not None and d["chest"] < civic["float"]:
            out.append(f"event {e.id}: alms took the chest under its float ({d})")
        elif e.kind == "chest_spent" and (d.get("for") == "upkeep") != (civic is not None):
            out.append(f"event {e.id}: chest_spent {d}")
        elif e.kind == "commission":
            r = ev(e.parents[0]) if len(e.parents) == 1 else None
            to = d.get("to")
            ok = market is not None and r is not None and r.kind == "receipt" and r.data["action"] == "buy_food" \
                and r.data["ok"] and isinstance(to, list) and all(isinstance(x, list) and len(x) == 2 for x in to)
            if ok:
                ids, shares = [i for i, _ in to], [n for _, n in to]
                ok = d["meals"] == r.data["food"] > 0 and d["coin"] == market["commission"] * d["meals"] \
                    and sum(shares) == d["coin"] and max(shares) - min(shares) <= 1 \
                    and shares == sorted(shares, reverse=True) and ids == sorted(ids) \
                    and ids == [i for i in k["duty"] if i != r.actor] and e.actor is None and e.origin == "rule"
            if not ok:
                out.append(f"event {e.id}: commission {d} on {e.parents} (duty {k['duty']})")
        elif e.kind == "receipt" and d["action"] == "buy_food" and d["ok"] and d.get("food", 0) > 0 \
                and market is not None and market["commission"] > 0:
            paid = [x for x in new if x.kind == "commission" and x.parents == [e.id]]
            payees = [i for i in k["duty"] if i != e.actor]
            if len(paid) != (1 if payees else 0):
                out.append(f"event {e.id}: buy of {d['food']} with payees {payees}, commissions {len(paid)}")
        elif e.kind == "chest_gift":
            act = ev(e.parents[0]) if len(e.parents) == 1 else None
            what = "food" if "food" in d else "coin"
            n = (act.data.get("count", 1) if act is not None else None)
            r = [x for x in new if x.kind == "receipt" and x.data["action"] == "give_chest" and e.id in x.parents]
            if what == "food":
                store += d["food"]
            if civic is None or not civic.get("gift") or act is None or act.kind != "act" or act.origin != "player" \
                    or act.actor != e.actor or act.data.get("action") != "give_chest" \
                    or act.data.get("what", "coin") != what or e.origin != "rule" or type(n) is not int or n <= 0 \
                    or set(d) != ({"food", "store"} if what == "food" else {"coin", "chest"}) or d[what] != n \
                    or (what == "food" and d["store"] != store) or (what == "coin" and d["chest"] < n) \
                    or len(r) != 1 or r[0].parents != [act.id, e.id] or r[0].data != {
                        "action": "give_chest", "ok": True, "why": "gave to the village", "what": what, "count": n}:
                out.append(f"event {e.id}: a gift to the village {d} that its act {e.parents} doesn't give")
    if civic is not None:  # (a store_in fills it no further than its target, checked above; a gift of food may)
        if st["store"]["food"] != store or store < 0:
            out.append(f"store ledger: the granary holds {st['store']['food']}, the log gives {store} (target {target})")
    elif "store" in st:
        out.append("a granary in a world without civic")
    return out + _hearth_violations(sim, new, k)


def _hearth_violations(sim: Sim, new: list[Event], k: dict) -> list[str]:
    """Engine 158 (F-C, Wave D blueprint §3.3.5; Economy._hearth, _shelf_buy, _stipend, _do_light_hearth, _hearth_buy;
    Sickness._shelf_dose), per event and on the state after the tick. `k` is keyed_violations', with what Checker.after
    adds as the tick opened: the shelf (`goods_store`, by good), the goods stall's stock, prices and price steps
    (`good_stocks`, `good_prices`, `good_steps`), the chest (`chest`) and every inventory (`inv`), from which _inv_at
    gives what each holds at an event (the player's acts land first, at the step's start). Winter and the shelf's days
    are the year stake's as genesis recorded it, worked out here (not read off Economy._winter or _shelf_day). A world
    without the stake has none of its events or state. With it: a shelf buy only at the day's last tick on a shelf
    day, as much as the shelf has room for, the stall holds and the chest pays above its float, at the price in force,
    citing that price's step where the good stands above its posted price, and one of the stall's buys (PC-7b). At the
    night's `at` on a winter day each family's hearth is lit exactly once that day (light_hearth from 17:00, or the
    rule) or goes cold. The rule's payer is the member not held with the most wood (ties lowest id); with none holding
    any, the shelf's wood (its `store_out` by the lowest-id grown member not held, then the `spent` that names nobody,
    citing it), else `cold` (no wood on the shelf either), citing at most a failed buy of the household's. A held
    body's wood goes only by its light_hearth (cited by its `spent`, which its receipt cites). A shelf remedy only at
    06:00, to a sick villager not held and not dosed this sickness whose household (members not held) holds none and
    can't buy one, its dose citing it. The healers' stipend: at dusk each well healer in id order while the chest holds
    more than its float, never past it. The harvest's wood: one buy a household and day, on a winter-stock trip, marked
    in the household's `stocked`, by its lowest-id grown member not held with a winter-stock order today, of the
    winter's days of burning less the wood its members not held have (as far as its coin and the stall go), worded
    "bought" (Wave F Trap 1: "bought good" is the player's buy_at_stall). The shelf's ledger, by good, and its caps.
    (That a hearth lit by hand is lit at home is presence_violations', which follows where each body stands.)"""
    from .sim_economy import HEARTH_FROM, STIPEND_AT
    st, out = sim.state, []
    stakes = st.get("stakes", {})
    h, civic = stakes.get("hearth"), stakes.get("civic")
    if h is None:
        out += [f"event {e.id}: {e.kind} {e.data} in a world without the hearth stake" for e in new
                if e.kind in ("store_in", "store_out") and "food" not in e.data or e.kind == "cold"
                or e.kind == "spent" and e.data.get("on") == "hearth" or e.kind == "produce" and e.data.get("for") == "healer"
                or e.kind == "receipt" and e.data["action"] == "light_hearth" and e.data["ok"]]
        if "hearth" in st or set(st.get("store", {})) - {"food"}:
            out.append("a hearth's state or a village shelf in a world without the hearth stake")
        return out
    ag, fams, inv0, sk, events = st["agents"], st["families"], k["inv"], st.get("sick", {}), sim.events
    tick = k["tick"]
    day, at = tick // TICKS_PER_DAY, tick % TICKS_PER_DAY
    yields = (stakes.get("year") or {}).get("yields") or []

    def wintry(d):  # Economy._winter, from the year stake as genesis recorded it
        return bool(yields) and yields[d % len(yields)] == 0

    def shelf_day(d):  # Economy._shelf_day: winter `lead_days` off or less (today counts), or winter tomorrow
        ahead = next((j for j in range(len(yields)) if wintry(d + j)), None)
        return ahead is not None and ahead <= h["lead_days"] or wintry(d + 1)
    winter = wintry(day)
    burn = winter and at == h["at"]
    shelf = h["shelf"]
    gstore, gstock = {g: k["goods_store"].get(g, 0) for g in shelf}, dict(k["good_stocks"])
    marks = st.get("hearth", {})
    cures = [g for g, row in stakes["goods"]["items"].items() if row["use"] == "sick"]
    n0 = new[0].id if new else len(events)
    by_id = {e.id: e for e in new}

    def ev(i):
        return by_id.get(i) or (events[i] if type(i) is int and 0 <= i < len(events) else None)

    def family(f):
        return fams[f] if type(f) is int and 0 <= f < len(fams) else None

    def have(m, g, upto):  # what m holds of g just before event `upto` of the tick
        return _inv_at(inv0, events, n0, upto, m, g)

    def chest_at(upto):  # the chest just before event `upto` of the tick (Checker.after's chest ledger's terms)
        c = k["chest"]
        for x in new:
            if x.id >= upto:
                break
            if x.kind in ("tithe", "chest_gift"):
                c += x.data.get("coin", 0)
            elif x.kind in ("alms", "chest_spent", "store_in") or x.kind == "produce" and x.data.get("from") == "chest":
                c -= x.data.get("coin", 0)
        return c
    held = st.get("player", {}).get("agent")  # the body held as the tick opened, from the state after it, back
    for e in reversed(new):
        if e.origin == "player" and e.kind in ("release", "possess"):
            held = e.actor if e.kind == "release" else None  # (a possess of another body releases the first)
    seen, stipends, harvest = Counter(), [], Counter()
    for e in new:
        d = e.data
        if e.origin == "player" and e.kind in ("release", "possess"):
            held = e.actor if e.kind == "possess" else None
        if e.kind == "receipt" and d["ok"] and d["action"] in STALL_BUYS + STALL_SELLS or e.kind == "sell_good":
            for g, n in (d.get("goods") or {}).items():
                gstock[g] = gstock.get(g, 0) + (n if e.kind == "sell_good" or d["action"] in STALL_SELLS else -n)
        if e.kind == "store_in" and "food" not in d:
            gs = [g for g in d if g in shelf]
            g = gs[0] if len(gs) == 1 else None
            n, price = d.get(g), k["good_prices"].get(g)
            ok = g is not None and type(n) is int and n > 0 and type(price) is int and price > 0
            if ok:
                room, paid_from, step = shelf[g] - gstore[g], chest_at(e.id), k.get("good_steps", {}).get(g)
                cause = [step] if step is not None and price > stakes["goods"]["items"][g]["price"] else []
                ok = (at == TICKS_PER_DAY - 1 and h["chest_buy"] and civic is not None and shelf_day(day)
                      and e.actor is None and e.origin == "rule"
                      and set(d) == {g, "coin", "price", "room", "chest", "store"} and d["price"] == price
                      and d["coin"] == n * price and d["room"] == room and d["chest"] == paid_from - n * price
                      and n == min(room, gstock.get(g, 0), max(0, paid_from - civic["float"]) // price)
                      and d["store"] == gstore[g] + n and e.id in st["goods_stall"][g]["buys"]
                      and e.parents == cause and all((p := ev(i)) is not None and p.kind == "good_price"
                                                     and p.data["good"] == g for i in e.parents))
                gstore[g] += n
                gstock[g] = gstock.get(g, 0) - n
            if not ok:
                out.append(f"event {e.id}: shelf buy {d} (shelf {gstore}, stall {gstock}, prices {k['good_prices']})")
        elif e.kind == "store_out" and "food" not in d:
            gs = [g for g in d if g in shelf]
            g = gs[0] if len(gs) == 1 else None
            if g is not None and type(d[g]) is int:
                gstore[g] -= d[g]
            ok = False
            if g == "wood" and d.get("why") == "hearth":
                fam = family(d.get("household"))
                free = [m for m in fam["members"] if m != held] if fam else []
                grown = [m for m in free if ag[m]["role"] not in ("child", "elder")]
                burned = [x for x in new if x.kind == "spent" and x.parents == [e.id]]
                ok = (fam is not None and burn and e.origin == "rule" and not e.parents and gstore[g] >= 0
                      and d == {"wood": 1, "why": "hearth", "household": fam["id"], "store": gstore[g]}
                      and e.actor == (min(grown) if grown else None) and not any(have(m, g, e.id) > 0 for m in free)
                      and len(burned) == 1 and burned[0].actor is None and burned[0].data == {
                          "goods": {"wood": 1}, "on": "hearth", "household": fam["id"], "store": 1})
            elif g == "remedy" and d.get("why") == "sick" and type(e.actor) is int and 0 <= e.actor < len(ag):
                a = e.actor
                house = [m for m in fams[ag[a]["family"]]["members"] if m != held]
                # (_inv_at follows a dose's `spent` but not the shelf's `store_out` before it: the tick's earlier
                # draws to the household are added back here)
                holds = sum(have(m, c, e.id) for m in house for c in cures) + sum(
                    1 for x in new if x.id < e.id and x.kind == "store_out" and x.data.get("why") == "sick"
                    and x.data.get("to") in house)
                price, coin = k["good_prices"]["remedy"], have(a, "coin", e.id)
                purse = "purse" in stakes["goods"] and any(
                    have(m, "coin", e.id) >= price - coin + k["price"] for m in house
                    if m != a and ag[m]["role"] != "child")
                dose = [x for x in new if x.kind == "spent" and x.data.get("on") == "sick" and e.id in x.parents]
                src = sk.get("src", {}).get(str(a))
                ok = (at == 36 and e.origin == "rule" and a != held and gstore[g] >= 0
                      and d == {"remedy": 1, "why": "sick", "to": a, "store": gstore[g]}
                      and str(a) in sk.get("ill", {}) and type(src) is int and e.parents == [src] and holds == 0
                      and not (gstock.get("remedy", 0) > 0 and (coin >= price or purse))
                      and len(dose) == 1 and dose[0].actor == a and dose[0].data == {"goods": {"remedy": 1}, "on": "sick"}
                      and not any(x.kind == "spent" and x.data.get("on") == "sick" and x.actor == a  # undosed this
                                  for x in (events[src:e.id] if 0 <= src < e.id else ())))  # sickness till now
            if not ok:
                out.append(f"event {e.id}: shelf draw {d} by {e.actor} (shelf {gstore}, held {held})")
        elif e.kind == "spent" and d.get("on") == "hearth":
            fam = family(d.get("household"))
            if fam is not None:
                seen[fam["id"]] += 1
            par = ev(e.parents[0]) if len(e.parents) == 1 else None
            if "store" in d:  # the shelf's wood, held to its store_out above
                ok = fam is not None and par is not None and par.kind == "store_out" and e.actor is None \
                    and par.data.get("why") == "hearth" and par.data.get("household") == fam["id"]
            elif par is not None and par.kind == "act" and par.origin == "player":  # light_hearth
                lit = [x for x in new if x.kind == "receipt" and x.data["action"] == "light_hearth" and e.id in x.parents]
                ok = (fam is not None and winter and HEARTH_FROM <= at < h["at"] and e.origin == "rule"
                      and par.actor == e.actor == held and par.data.get("action") == "light_hearth"
                      and ag[e.actor]["family"] == fam["id"]
                      and d == {"goods": {"wood": 1}, "on": "hearth", "household": fam["id"]}
                      and len(lit) == 1 and lit[0].parents == [par.id, e.id]
                      and lit[0].data == {"action": "light_hearth", "ok": True, "why": "lit the hearth"})
            else:  # the night's rule
                free = [m for m in fam["members"] if m != held] if fam else []
                wood = {m: have(m, "wood", e.id) for m in free}
                payer = max((m for m in free if wood[m] > 0), default=None, key=lambda m: (wood[m], -m))
                ok = (fam is not None and burn and e.origin == "rule" and not e.parents and payer is not None
                      and e.actor == payer and d == {"goods": {"wood": 1}, "on": "hearth", "household": fam["id"]})
            if not ok or marks.get("warm", {}).get(str(d.get("household"))) != day:
                out.append(f"event {e.id}: a hearth lit {d} by {e.actor} citing {e.parents} (held {held})")
        elif e.kind == "cold":
            fam = family(d.get("household"))
            if fam is not None:
                seen[fam["id"]] += 1
            free = [m for m in fam["members"] if m != held] if fam else []
            if not (fam is not None and burn and e.origin == "rule" and e.actor is None
                    and d == {"household": fam["id"], "members": fam["members"]} and gstore["wood"] < 1
                    and not any(have(m, "wood", e.id) > 0 for m in free) and len(e.parents) <= 1
                    and all((p := ev(i)) is not None and p.kind == "receipt" and p.data["action"] == "stall_buy"
                            and not p.data["ok"] and ag[p.actor]["family"] == fam["id"] for i in e.parents)
                    and marks.get("cold", {}).get(str(fam["id"])) == day):
                out.append(f"event {e.id}: a cold hearth {d} citing {e.parents} (shelf {gstore}, held {held})")
        elif e.kind == "produce" and d.get("for") == "healer":
            stipends.append(e)
        elif e.kind == "receipt" and d["action"] == "light_hearth" and d["ok"] and not (
                len(e.parents) == 2 and (x := ev(e.parents[1])) is not None and x.kind == "spent"
                and x.data.get("on") == "hearth"):
            out.append(f"event {e.id}: light_hearth {d} with no wood burned")
        elif e.kind == "receipt" and d["action"] == "stall_buy" and e.parents \
                and (src := ev(e.parents[0])) is not None and src.kind == "stock":  # the harvest's wood (Trap 3)
            f = ag[e.actor]["family"]
            harvest[f] += 1
            members = fams[f]["members"]
            i, lo, before, ordered = n0 - 1, day * TICKS_PER_DAY, 0, set()  # and none earlier today
            while i >= 0 and events[i].tick >= lo:
                x = events[i]
                if x.kind == "receipt" and x.data["action"] == "stall_buy" and x.parents and x.actor is not None \
                        and events[x.parents[0]].kind == "stock" and ag[x.actor]["family"] == f:
                    before += 1
                elif x.kind == "stock" and x.actor in members:
                    ordered.add(x.actor)
                i -= 1
            ordered |= {x.actor for x in new if x.id < e.id and x.kind == "stock" and x.actor in members}
            # its buyer the lowest-id grown member not held with a winter-stock order today; its wood the winter's
            # days of burning less what the members not held have, as far as its coin and the stall go; "bought"
            free = [m for m in members if m != held]
            buyer = min((m for m in free if ag[m]["role"] not in ("child", "elder") and m in ordered), default=None)
            want = next((j for j in range(1, len(yields) + 1) if not wintry(day + j)), 1) - 1 \
                - sum(have(m, "wood", e.id) for m in free)
            price, coin = k["good_prices"].get("wood"), have(e.actor, "coin", e.id)
            n = (d.get("goods") or {}).get("wood")
            stock = gstock.get("wood", 0) + (n if d["ok"] and type(n) is int else 0)  # as the buy found it
            if d["ok"]:
                right = d["why"] == "bought" and set(d["goods"]) == {"wood"} and type(price) is int and price > 0 \
                    and type(coin) is int and n == min(want, coin // price, stock)
            else:
                right = d["why"] == "none to sell" if stock <= 0 else (
                    d["why"] == "no coin" and type(coin) is int and type(price) is int and coin < price)
            if harvest[f] + before > 1 or marks.get("stocked", {}).get(str(f)) != day or e.actor != buyer \
                    or want <= 0 or not right:
                out.append(f"event {e.id}: a household's winter wood {d} by {e.actor} (held {held}, buyer {buyer}, "
                           f"want {want}, coin {coin}, stall {stock})")
    if burn:  # every family's hearth lit once tonight (from 17:00) or cold
        lo, i, earlier = day * TICKS_PER_DAY + HEARTH_FROM, n0 - 1, Counter()
        while i >= 0 and events[i].tick >= lo:
            x = events[i]
            if x.kind == "spent" and x.data.get("on") == "hearth":
                earlier[x.data.get("household")] += 1
            i -= 1
        out += [f"family {fam['id']}: its hearth lit {earlier[fam['id']]} times before tonight's burn and "
                f"{seen[fam['id']]} at it" for fam in fams if fam["members"] and earlier[fam["id"]] + seen[fam["id"]] != 1]
    want = []  # the stipend, at dusk: each well healer in id order while the chest holds more than its float
    if h["healer_stipend"] and at == STIPEND_AT and civic is not None:
        # the chest as the rule found it, after the step's acts landed: at its first stipend, or with none paid, as the
        # tick opened and the gifts of acts that landed then (a late act lands after the rule)
        chest = chest_at(stipends[0].id) if stipends else k["chest"] + sum(
            x.data.get("coin", 0) for x in new if x.kind == "chest_gift" and x.parents
            and (p := ev(x.parents[0])) is not None and not p.data.get("late"))
        fell, got_over = {e.actor for e in new if e.kind == "sick"}, {e.actor for e in new if e.kind == "recover"}
        for a in ag:  # (well as the tick opened: not ill, or ill only from this tick's sickness; or over it this tick)
            if a["role"] != "healer" or (str(a["id"]) in sk.get("ill", {}) and a["id"] not in fell) \
                    or a["id"] in got_over:
                continue
            n = min(h["healer_stipend"], max(0, chest - civic["float"]))
            if n <= 0:
                break
            want.append((a["id"], n))
            chest -= n
    if [(e.actor, e.data.get("coin")) for e in stipends] != want or any(
            e.data != {"coin": e.data.get("coin"), "from": "chest", "for": "healer"} or e.parents or e.origin != "rule"
            for e in stipends):
        out.append(f"stipends {[(e.actor, e.data) for e in stipends]}, the rule's {want} (chest {k['chest']})")
    for g, cap in shelf.items():  # the shelf's ledger and caps
        have_g = st["store"].get(g, 0)
        if have_g != gstore[g] or not 0 <= have_g <= cap:
            out.append(f"shelf ledger: the store holds {have_g} {g}, the log gives {gstore[g]} (cap {cap})")
    if not set(st["store"]) <= {"food", *shelf} or not set(marks) <= {"warm", "cold", "stocked"}:
        out.append(f"the village store holds {sorted(st['store'])}, the hearth keeps {sorted(marks)}")
    return out


_RECORD_TIERS = {"kept": records.LEDGER, "mended": records.LEDGER, "gift": records.LEDGER,
                 "refused": records.LEDGER, "stolen": records.WITNESSED, "met": records.WITNESSED,
                 "fire": records.WITNESSED, "told": records.TOLD, "rumor": records.RUMOR}


def records_violations(sim: Sim, carry=None) -> list[str]:
    """Audit the visible prefix, including retired lines. Checker indexes exclusions once as the cursor moves."""
    st, events = sim.state, sim.events
    if not st.get("stakes", {}).get("memory", {}).get("records"):
        return []
    cursor = st.get("records_upto")
    now = sim._window if sim._window is not None else max(0, st["tick"] - 1)
    if type(cursor) is not int or not 0 <= cursor <= len(events) or (cursor and events[cursor - 1].tick >= now) \
            or (cursor < len(events) and events[cursor].tick < now):
        return [f"records cursor {cursor} does not end before tick {now}"]
    if carry is None:
        carry = {}
    retired = carry.setdefault("retired", set())
    for i in range(carry.get("cursor", 0), cursor):
        e = events[i]
        if e.kind == "contract":
            retired.update((owner, "told", p) for owner in e.data["parties"] for p in contract_ancestors(events, e))
        elif e.kind == "unheld":
            retired.update((owner, "told", e.data["line"]) for owner in (e.actor, e.data["to"]))
        elif e.kind in ("kept", "mended"):
            retired_gifts = set(e.parents) | set(e.data.get("payments", ()))
            retired.update((owner, "gift", p) for owner in (e.actor, e.data["to"]) for p in retired_gifts)
    carry["cursor"] = cursor
    out = []
    for a in st["agents"]:
        owner = a["id"]
        said, rows = a.get("own_said"), a.get("records")
        if not isinstance(said, list) or len(said) > records.OWN_SAID_KEEP or any(
                type(i) is not int or not 0 <= i < cursor or events[i].actor != owner or events[i].kind not in records.SPEECH
                for i in said) or sorted(set(said)) != said:
            out.append(f"agent {owner}: invalid own_said")
        if not isinstance(rows, list):
            out.append(f"agent {owner}: missing records")
            continue
        counts, last = Counter(), -1
        for row in rows:
            if not isinstance(row, list) or len(row) != 10:
                out.append(f"agent {owner}: malformed record")
                continue
            r = records.Record(*row)
            if type(r.event) is not int or not last < r.event < cursor or r.tick != events[r.event].tick or r.tick >= now:
                out.append(f"agent {owner}: record {r.event} out of order or outside the visible prefix")
                continue
            last = r.event
            if r.kind not in _RECORD_TIERS or r.tier != _RECORD_TIERS[r.kind]:
                out.append(f"agent {owner}: wrong tier for {r.kind}")
                continue
            if (owner, r.kind, r.event) in retired:
                out.append(f"agent {owner}: retained {r.kind} {r.event}")
            counts[r.tier] += 1
        if any(n > records.CAPS[tier] for tier, n in counts.items()):
            out.append(f"agent {owner}: records over cap {counts}")
    return out


class Checker:
    """Wraps sim.step: the food and coin ledgers balance against the tick's events, and the state,
    the new log entries and every agent's traits (which no mind may change) stay valid."""

    def __init__(self, sim: Sim):
        self.sim = sim
        self.traits = [dict(a["traits"]) for a in sim.state["agents"]]
        self.where = {a["id"]: a["place"] for a in sim.state["agents"]}
        self.bodies = Bodies(sim)  # reach-1: where each one stands, followed from the log
        self._records: dict = {}
        self._feel: dict = {}  # living-3: what the log gives each villager to feel (feel_violations)
        self._wants: dict = {}  # mind-wants: the intentions the log gives each villager (wants_violations)
        self._cause: dict = {}  # Phase 4 step 1: the promises put to villagers and decided (cause_violations)
        self._declared: dict = {}
        self._supplied_intents: dict = {}
        self._intents: dict = {}
        self._acts: dict = {}  # Phase 4 step 2: the decisions on acts (acts_violations)
        self._stride: dict = {}  # stride-1: what the held body has kept of its real-time walking (stride_violations)
        self.things = Things(sim)  # things-1: the ledger of things, followed from the log
        self.taps = Taps()  # typed-acts: what a chip last handed whom, followed from the log
        self.debts = Debts()  # part B: what each clause of goods still owes, followed from the log
        self._released: dict = {}  # the release fault: each possess's release (release_violations)
        release_violations(sim.events, 0, self._released)
        for e in sim.events:
            self.taps.see(e, sim.events)
            self.debts.see(e)

    def before(self, acts=()):
        """Call right before sim.step(acts)."""
        sim = self.sim
        self._tick, self._n0, self._totals = sim.state["tick"], len(sim.events), totals(sim)
        # An intent already present before its creation tick cannot have been set by Sim.step.
        for a in sim.state["agents"]:
            it = a["intent"]
            if it is not None and it.get("tick") == self._tick:
                eid = it.get("event")
                if type(eid) is int and 0 <= eid < self._n0 and sim.events[eid].kind == "possess":
                    self._supplied_intents[a["id"]] = (it, sim.events[eid])
        self._goods = goods_totals(sim)
        self._good_prices = {g: sim._good_price(g) for g in (sim._goods() or {}).get("items", {})}  # in force this step
        self._good_stocks = {g: st["stock"] for g, st in sim.state.get("goods_stall", {}).items()}  # held as it starts
        self._good_steps = {g: st["step"] for g, st in sim.state.get("goods_stall", {}).items()}  # each price's step
        self._src_stocks = {r["id"]: r.get("stock") for r in sim.state.get("sources", {}).get("list", [])}
        self._src_took = {a["id"]: a["src"] for a in sim.state["agents"] if a.get("src") is not None}  # step 5a
        self._worn = {(a["id"], g): n for a in sim.state["agents"] for g, n in a.get("wear", {}).items()}
        self._chest = sim.state.get("chest", 0)
        # Engine 157 (K1, K3): the granary, the stall and its cap, and the traders on duty as the tick opens (a meal sold
        # pays them: Sim._duty). Read before the tick's first act: call before() before any take() of the tick (the
        # live runner's order), or the duty read here is the engine's own record of the tick's opening (Sim._duty)
        self._keyed = {"tick": self._tick, "price": sim._price(), "stall": sim.state["market_food"],
                       "cap": sim._market_cap(), "store": sim.state.get("store", {}).get("food", 0),
                       "duty": (on_duty(sim) if sim._window != self._tick else list(sim._duty))
                       if sim.state.get("stakes", {}).get("market") is not None else []}
        self._inv = {a["id"]: dict(a["inv"]) for a in sim.state["agents"]}
        self._price, self._sell = sim._price(), sim._sell_price()  # in force for the whole step (B5 year-1)
        burned = {act["family"] for act in acts if act["kind"] == "fire"}  # two fires on one family burn once
        self._burned = sum(sim.state["agents"][m]["inv"]["food"] for f in sorted(burned)
                           for m in sim.state["families"][f]["members"])

    def after(self) -> list[str]:
        """Call right after the step; returns its violations, each prefixed with the tick."""
        sim, n0 = self.sim, self._n0
        new = sim.events[n0:]
        produced = sum(e.data.get("food", 0) for e in new if e.kind == "produce") \
            + sum(e.data["food"] for e in new if e.kind == "used")  # things-1: what the ground gave a player
        eaten = sum(1 for e in new if e.kind == "eat")
        spoiled = sum(e.data["market_food_lost"] for e in new if e.kind in ("spoil", "blight"))
        coin_made = sum(e.data.get("coin", 0) for e in new if e.kind == "produce")
        sold = sum(e.data["food"] for e in new if e.kind == "sell")
        stall_paid = sum(e.data["coin"] for e in new if e.kind == "sell_good") \
            + sum(e.data["coin"] for e in new if e.kind == "receipt" and e.data["action"] in STALL_SELLS and e.data["ok"])
        stall_took = sum(e.data["coin"] for e in new  # step 3a: the goods stall mints what it pays and keeps what it
                         if e.kind == "receipt" and e.data["action"] in STALL_BUYS and e.data["ok"])  # is paid
        bought = sum(e.data["food"] for e in new
                     if e.kind == "receipt" and e.data["action"] == "buy_food" and e.data["ok"])
        (food0, coin0), (food1, coin1) = self._totals, totals(sim)
        want_food = produced - eaten - self._burned - spoiled
        tithed = sum(e.data["coin"] for e in new if e.kind == "tithe")
        spent = sum(e.data["coin"] for e in new if e.kind == "chest_spent")
        alms = sum(e.data["coin"] for e in new if e.kind == "alms")  # chest to villager (B5 alms-1)
        # Engine 157: K3's commission is minted beside a meal's price; K1's watch wage (a `produce` "from" "chest", in
        # coin_made) and the granary's buys (`store_in`) come out of the chest; a gift to the village (give_chest) moves
        # coin from the giver into the chest, or food into the granary (which totals counts as the village's food)
        commission = sum(e.data["coin"] for e in new if e.kind == "commission")
        watch = sum(e.data["coin"] for e in new if e.kind == "produce" and e.data.get("from") == "chest")
        granary = sum(e.data["coin"] for e in new if e.kind == "store_in")
        gift = sum(e.data.get("coin", 0) for e in new if e.kind == "chest_gift")
        want_coin = coin_made + self._sell * sold - self._price * bought - tithed + alms + stall_paid - stall_took \
            + commission - gift
        out = []
        if food1 - food0 != want_food:
            out.append(f"food ledger: {food1 - food0} vs {want_food}")
        if coin1 - coin0 != want_coin:
            out.append(f"coin ledger: {coin1 - coin0} vs {want_coin}")
        chest = sim.state.get("chest", 0)
        want_chest = tithed - spent - alms - watch - granary + gift
        if chest - self._chest != want_chest or chest < 0:
            out.append(f"chest ledger: {chest - self._chest} vs {want_chest}")
        store0 = {g: self._goods[g] - sum(inv.get(g, 0) for inv in self._inv.values()) - self._good_stocks.get(g, 0)
                  for g in self._goods}  # Engine 158 (F-C): the shelf as the tick opened (goods_totals counts it)
        out += keyed_violations(sim, new, {**self._keyed, "goods_store": store0, "good_stocks": self._good_stocks,
                                           "good_prices": self._good_prices, "good_steps": self._good_steps,
                                           "chest": self._chest, "inv": self._inv})
        out += standing_violations(sim, n0)
        for g, held in goods_totals(sim).items():  # economy-1: a good is made only at work and goes only by use
            want = sum(e.data["goods"].get(g, 0) for e in new if e.kind == "made") \
                - sum(e.data["goods"].get(g, 0) for e in new if e.kind == "spent")
            if held - self._goods[g] != want:
                out.append(f"{g} ledger: {held - self._goods[g]} vs {want}")
        out += goods_violations(sim)
        out += source_violations(sim) + source_log_violations(sim.events, n0, self._src_stocks if n0 > 1 else None,
                                                              self._src_took if n0 > 1 else None)
        out += wear_violations(sim, self._worn, new)
        out += goods_log_violations(sim.events, n0, self._good_prices, self._good_stocks if self._good_stocks else None)
        out += [f"event {e.id}: purse keeps {e.data['keep']}, a meal costs {self._price}"  # step 3b: the meal's price
                for e in new if e.kind == "purse" and e.data["keep"] != self._price]         # in force this step
        out += state_violations(sim)
        out += agenda_violations(sim, self._supplied_intents)
        out += intent_violations(sim, self._intents)
        out += slot_violations(sim)
        if sim.state.get("stakes", {}).get("memory", {}).get("records"):
            out += records_violations(sim, self._records)
        out += log_violations(sim.events, n0)
        out += presence_violations(sim.events, n0, self.where, self.bodies, self.things)
        out += thing_violations(sim, self.things)
        out += deal_violations(sim.events, n0, sim.state.get("player", {}).get("agent"))
        out += promise_violations(sim.events, n0)
        out += relay_violations(sim.events, n0)
        out += come_violations(sim.events, n0)
        out += recipient_violations(sim.events, n0, sim.map["places"])
        out += voice_violations(sim, n0)
        out += sayback_violations(sim.events, n0)
        out += answer_violations(sim.events, n0)
        out += free_violations(sim, n0)
        out += living_violations(sim, n0)
        out += typed_violations(sim, n0, self.taps, inv_before=self._inv, price_before=self._price)
        out += paid_violations(sim, n0, self.debts)
        out += stride_violations(sim.events, n0, self._stride)
        out += feel_violations(sim, n0, self._feel)
        out += wants_violations(sim, n0, self._wants, inv_before=self._inv)
        out += cause_violations(sim.events, n0, self._cause)
        if self._cause["on"]:
            out += cause_note_violations(sim, n0)
        out += acts_violations(sim.events, n0, self._acts)
        out += declared_violations(sim.events, n0, self._declared)
        if self._declared["pending"]:
            out.append("D7 declaration without a same-tick effect")
        out += release_violations(sim.events, n0, self._released)
        if [a["traits"] for a in sim.state["agents"]] != self.traits:
            out.append("a mind changed someone's traits")
        return [f"tick {self._tick}: {v}" for v in out]

    def step(self, acts=()) -> list[str]:
        self.before(acts)
        self.sim.step(acts)
        return self.after()
