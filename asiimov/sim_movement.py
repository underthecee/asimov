"""Where a body is: the tile map, reach and sight, walking, and the player's own walk.

A part of Sim (asiimov/sim.py, which has the tick and the day's routine: waking, plans, steps, sleep). The methods
were moved here whole from sim.py on 2026-12-03; the log and every prompt are byte for byte what they were.
"""
from bisect import insort

from .worldmap import REACH, SEE, WALK, near, own_tiles, place_at, position, slot, step_toward, tile_at, travel_ticks
from .sim_base import DEFAULT_STEP_TICKS, IDLE_TICKS, SUB, WORKPLACE, _is_int

# What a plan block can say. "shop" (engine 7) goes to the market and buys on arrival, so buying food
# can be planned: at engine 6 it took a hunger crisis, and 13 of 22 4B guard-days had none.
# verbs-1 (B4): these lists are read from the verb table (verbs.py), each the literal it was, in its order.
ACTIVITY_PLACE = {"socialize": "plaza", "shop": "market", "explore": "woods"}  # work: WORKPLACE; else home
# Engine 158 (playtest P1, §3.1): a walker the player's line or hail stopped on a tile inside the place the player's body
# stands in is with the body while it waits there (_waits_inside), so its answer isn't `apart` and a give to it lands.
# Read by _near itself, so _apart, the declare menu, the settles and the view (inhabitant.view's `seen` reach) agree, and
# by the presence check (invariants.Bodies.waits_inside). A seam: False for 157.
HEAR_INSIDE = True


class Movement:
    # ------------------------------------------------------------------ where a body is: the map, reach and sight
    def _use_source_spot(self, a: dict) -> bool:
        """Whether a body at work on a source derives its tile beside the source (villagers only; held bodies match Bodies.tile)."""
        return not self._possessed(a)

    def _dest(self, a: dict) -> str:
        """Where the agent is, or where it is walking to."""
        return a["route"]["to"] if a["route"] else a["place"]

    def _pos(self, a: dict) -> list[int]:
        places = self.map["places"]
        if not a["route"]:  # walk-1: a body the player walked stands on its own tile, in a place or in the open
            return list(a["at"]) if "at" in a else places[a["place"]]["anchor"]
        return position(a["route"], places[a["route"]["to"]]["anchor"], self.state["tick"])

    def pos(self, a: dict, t=None) -> list:
        """Where the body is at sim-time `t`, in ticks (space-1, B1.1): a pure function of the state, with `t`
        at or after the state's tick and whole or a Fraction; the state's tick when left out. Derived, never
        stored, but for a body the player walked (a["at"]). A villager at a place stands on its slot there,
        keyed by its id; a walker is where its route puts it at `t` - 1, between tiles when `t` is. Routes still
        run anchor to anchor (`_pos`), so no log of a world with no player changes.

        Why t - 1 (reach-1, Steering 2026-11-23 20:39Z): step T decides a walk that leaves at T, and the state
        it leaves is tick T + 1's, so the time between that step and the next is what shows the walk's first
        tick. A body is where the last step revealed it to be going, one tick behind its route: every walk is
        seen from its start, and the walker reaches its destination as the step that arrives it runs. It is
        derived only; the route, its arrival and the log are untouched."""
        if a["route"]:
            return position(a["route"], self.map["places"][a["route"]["to"]]["anchor"],
                            (self.state["tick"] if t is None else t) - 1)
        if "at" in a:
            return list(a["at"])
        if self._use_source_spot(a) and a.get("src") is not None and a["activity"] == "work":  # make-work-real: at work on a source, it stands
            spot = self._source_spot(a)                             # at it (derived, as its slot is)
            if spot is not None:
                return spot
        if a["place"] not in self._own_tiles:
            self._own_tiles[a["place"]] = own_tiles(self.map, a["place"])
        return slot(self._own_tiles[a["place"]], a["id"])

    def tile(self, a: dict, t=None) -> list[int]:
        """The tile the body stands on at `t`: the floor of each coordinate of pos()."""
        return [int(v // 1) for v in self.pos(a, t)]

    def reach(self, a: dict, b: dict, t=None) -> bool:
        """Whether the two can touch at `t` (B1.3): at one place, or one of them in the open and their tiles
        at most REACH apart."""
        if a["place"] is not None and b["place"] is not None:
            return a["place"] == b["place"]
        return near(self.tile(a, t), self.tile(b, t), REACH)

    def sees(self, a: dict, b: dict, t=None) -> bool:
        """Whether the two see each other at `t` (B1.4): at one place, or one of them in the open (walking, or
        a player's body standing there) and their tiles at most SEE apart. Two places hide each other."""
        if a["place"] is not None and b["place"] is not None:
            return a["place"] == b["place"]
        return near(self.tile(a, t), self.tile(b, t), SEE)

    def _together(self, a: dict, b: dict) -> bool:
        """Both have arrived at one place. Two walkers are never together. Every person action, talk and
        notice reads presence through here or through the tick's occupancy, which holds arrivals only."""
        return a["place"] is not None and a["place"] == b["place"]

    def _inside(self, a: dict, t: dict) -> bool:
        """hold-2: walker `t` is still seen on a tile of the place `a` stands in (it set off as a's line was on its
        way), so the line reaches it there and stops it."""
        return a["place"] is not None and t["route"] is not None \
            and place_at(self.map, self._tile_now(t)) == a["place"]

    def _apart(self, a: dict, sp: dict) -> bool:
        """hold-2: `a` answers `sp`, a player's body that is out of reach by now (it walked off, or its own day took
        it, while the answer was on its way)."""
        return self._possessed(sp) and not self._near(a, sp)

    def _await(self, aid: int, target, eid: int) -> None:
        """hold-2: a line recorded for this tick's fixed point, to one in reach as it was typed: the listener won't
        set off before it lands (see _act)."""
        agents = self.state["agents"]
        if _is_int(target) and 0 <= target < len(agents) and target != aid and not agents[target]["asleep"] \
                and self._near(agents[aid], agents[target]):
            self._spoken[target] = eid

    def _tile_now(self, a: dict) -> list[int]:
        """The tile the body stands on at the sim-time being resolved (B2.4: reach and sight are judged at
        the act's own t): the tick plus the time inside it of the last player act recorded for it, the whole
        tick with none. In whole numbers, and equal to tile(a, that time)."""
        tick = self.state["tick"]
        return self.tile_n(a, tick * SUB + (self._f if self._window == tick else 0))

    def tile_n(self, a: dict, n: int) -> list[int]:
        """tile(a, n / SUB) for a time given in SUBths of a tick, in whole numbers: a walker one tick behind
        its route (pos()), anyone else where it stands."""
        r = a["route"]
        return tile_at(r, self.map["places"][r["to"]]["anchor"], n - SUB, SUB) if r else self.tile(a)

    def can_hail(self, a: dict, b: dict, n: int) -> str | None:
        """Why `a` can't hail `b` at time n (in SUBths), or None: it must be walking, still on its way, and
        in sight then."""
        if not (a["place"] == b["place"] if a["place"] is not None and b["place"] is not None
                else near(self.tile_n(a, n), self.tile_n(b, n), SEE)):
            return "target not in sight"
        if b["route"] is None or self.tile_n(b, n) == list(self.map["places"][b["route"]["to"]]["anchor"]):
            return "not walking"  # at a place, or as good as there
        return None

    def _within(self, a: dict, b: dict, tiles: int) -> bool:
        """reach() and sees() at the sim-time being resolved: one place, or one of them in the open and
        their tiles at most `tiles` apart."""
        if a["place"] is not None and b["place"] is not None:
            return a["place"] == b["place"]
        return near(self._tile_now(a), self._tile_now(b), tiles)

    def _near(self, a: dict, b: dict) -> bool:
        """reach-1 (B1.3): whether a person act, a line or a handover between the two can happen. With the
        player's body on either side it is reach at the act's own time: one place, or one of them in the open
        and their tiles at most REACH apart, so a walker can be reached on its way. Between two villagers it
        is `_together`, as ever, so a world with no player is untouched. Engine 158 (P1): or one of the two a
        walker halted inside the other's place (_waits_inside)."""
        held = self.state.get("player", {}).get("agent")
        if held is None or held not in (a["id"], b["id"]):
            return self._together(a, b)
        return self._within(a, b, REACH) or self._waits_inside(a, b)

    def _waits_inside(self, a: dict, b: dict) -> bool:
        """Engine 158 (P1): one of the two is at a place and the other a walker halted (_halted) on a tile of it
        (_inside): while it waits there, the two are together. hold-2's line reaches such a walker and stops it, and
        its answer used to come back `apart` (the body was more than REACH from the tile it stopped on). With the
        player's body one of the two (_near asks only then, and the view of reach asks for the body); always False
        with HEAR_INSIDE off."""
        if not HEAR_INSIDE:
            return False
        return any(x["place"] is not None and self._halted(y) and self._inside(x, y) for x, y in ((a, b), (b, a)))

    def _halted(self, a: dict) -> bool:
        """Standing on its way because the player stopped it (a `halt` re-based its route) and not yet off again."""
        r = a["route"]
        return r is not None and r["depart"] >= self.state["tick"] and r["event"] is not None \
            and self.events[r["event"]].kind == "halt"

    def _halt(self, a: dict, ticks: int, parents) -> int | None:
        """reach-1: a walker the player hailed or spoke to stops where it is for `ticks` ticks (or stays
        stopped that long from now), then walks on to where it was going. Its route is re-based: from the
        tile it stands on at this moment, leaving when the hold ends (a tick earlier on the route's own clock,
        which a body is seen one tick behind: pos()), so nothing new is stored and it stands there until then. The `halt` event tells a reader of the log where it stands
        and when it leaves and arrives. Nothing happens to one that isn't walking."""
        r = a["route"]
        if r is None:
            return None
        tick = self.state["tick"]
        frm = self._tile_now(a)
        depart = max(tick + ticks - 1, r["depart"])
        if (frm, depart) == (list(r["from"]), r["depart"]):
            return r["event"]  # it already stands here until then: nothing to tell
        r["from"], r["depart"] = frm, depart
        r["arrive"] = depart + travel_ticks(frm, self.map["places"][r["to"]]["anchor"])
        r["event"] = self._emit("halt", "rule", a["id"], {"pos": frm, "place": r["to"], "depart": depart,
                                                         "arrive": r["arrive"]}, list(parents))
        return r["event"]

    def _walk_on(self, a: dict, parents):
        """reach-1: a halted walker sets off again now (its answer was to leave, or the player let the body
        go): the same walk from where it stands, as an `activity` event with its `from`, as any walk starts."""
        r, tick = a["route"], self.state["tick"]
        if r is None or r["depart"] <= tick:
            return
        r["depart"], r["arrive"] = tick, tick + travel_ticks(r["from"], self.map["places"][r["to"]]["anchor"])
        r["event"] = self._emit("activity", "rule", a["id"], {"activity": a["activity"], "place": r["to"],
                                                             "arrive": r["arrive"], "from": r["from"]}, list(parents))

    def _set_activity(self, a: dict, activity: str, place: str, parents, extra=None):
        """Start `activity` at `place`: there at once if the agent is already there or headed there, else a
        walk from where it is now (which turns a walker around mid-route). The event's `arrive` is the tick
        it gets there. `extra` is added to the event (hold-1: why the world moved a held body)."""
        tick = self.state["tick"]
        if place != self._dest(a):
            frm = self._pos(a)
            arrive = tick + travel_ticks(frm, self.map["places"][place]["anchor"])
            a["place"], a["route"] = (place, None) if arrive == tick else \
                (None, {"from": frm, "to": place, "depart": tick, "arrive": arrive, "event": None})
            if a.pop("at", None) is not None and (a["override"] or {}).get("do") == "roam":
                self._agenda_clear(a, "roam")  # walk-1: it leaves the tile the player put it on, and that stand is over
        a["activity"] = activity
        data = {"activity": activity, "place": place, "arrive": a["route"]["arrive"] if a["route"] else tick}
        new_route = a["route"] is not None and a["route"]["depart"] == tick
        if new_route:  # where the walk starts, so a reader of the log can place the walker at any tick
            data["from"] = a["route"]["from"]
        data.update(extra or {})
        eid = self._emit("activity", "rule", a["id"], data, parents)
        if new_route:
            a["route"]["event"] = eid

    def _bedtime_walk(self, a: dict):
        """Bedtime away from home: the world walks the agent home, and it eats on the way. It reflects and
        falls asleep when it gets there. No plan, step or habit authors these ticks."""
        if self._dest(a) != a["home"]:  # hold-1: a held body's walk home says it is bedtime's
            self._set_activity(a, "home", a["home"], [a["rhythm_event"]],
                               {"bedtime": True} if self._hold() and self._possessed(a) else None)
        self._eat(a)

    def _arrive(self, a: dict):
        """At the start of the arrival tick, before anyone acts. A planned shop block buys on arrival."""
        r = a["route"]
        a["place"], a["route"] = r["to"], None
        self._emit("arrive", "rule", a["id"], {"place": a["place"]}, [r["event"]])
        if a["activity"] == "shop" and a["place"] == "market" and self._running(a)[1] is None and not self._held(a):
            self._buy(a, a["plan_event"])  # the receipt cites the plan, as a shop block's always has. hold-1: a held

    def _place(self, a: dict, activity: str) -> str:
        return WORKPLACE[a["role"]] if activity == "work" else ACTIVITY_PLACE.get(activity, a["home"])

    def _do_go_to(self, a: dict, eid: int, action: str, target):
        return self._go_to(a, eid, target)

    # ------------------------------------------------------------------ go-to-1, walk-1: the player walks its body
    def _go_to(self, a: dict, eid: int, place: str):
        """The player's go_to: a one-off step that walks the body to `place` and keeps it there for the
        step's time (an activity's), unless another act replaces it. Its receipt says when it arrives, and
        a second receipt marks the arrival."""
        here, tick, r = a["place"] == place, self.state["tick"], a["route"]
        # The walk starts on the body's next _act, as every override's does, from where the body is then: this
        # tick's, for an act that landed before the tick ran (time-1b), or the next one's, for one that joined it.
        start = tick + 1 if self._late else tick
        frm = self._pos(a) if r is None else position(r, self.map["places"][r["to"]]["anchor"], start)
        arrive = tick if here else start + travel_ticks(frm, self.map["places"][place]["anchor"])
        grant = self._agenda_take(a, "go_to")
        self._agenda_put(a, grant, {"do": "go", "target": None, "place": place, "arrived": int(here), "event": eid,
                                    "left": DEFAULT_STEP_TICKS})
        return self._receipt(a, eid, "go_to", True, "already here" if here else "heading there",
                             extra={"place": place, "arrive": arrive})

    def _stride(self) -> int:
        """stride-1: the tiles a real second a held body may walk in this world (its hold stake's `stride`), or 0."""
        return self.state.get("stakes", {}).get("hold", {}).get("stride", 0)

    def _walk(self, a: dict, eid: int, to: list, late: bool, f: int = 0, w: int | None = None):
        """walk-1: the player's body steps toward tile `to`, x first and then y as every walker does. The engine
        holds the tile it stands on (a["at"]) and says which place that is: the one whose rectangle holds the
        tile, or none in the open, where it is with nobody, as a walker is. It stands there for a step's time,
        as go_to's body does, unless another act or walk replaces that. A walk scheduled before the tick is
        taken before anyone looks around; a late one (E4) at the tick's fixed point, after this tick's prompts
        were built, so villagers notice it next tick. The outcome is a `moved` event citing the act, or a failed
        receipt for a sleeper or at bedtime.

        time-1a (B2.2): how far is bounded by walking speed over sim-time, not by a tick's allowance. The body
        earns WALK tiles a tick as time passes (the act's t = tick + f/SUB), keeps at most one tick's walking
        while it stands (WALK tiles, which a body that hasn't walked yet has), and a walk spends a tile for a
        tile. It is clamped toward `to` and never refused for asking too far, so over any stretch it moves at
        most WALK tiles a tick plus what it had kept. p["walk"] = [the last walk's t in SUBths, what it kept
        after it, in SUBths of a tile]. Walks stamped on whole ticks move exactly as walk-1's did.

        stride-1: where the hold stake holds `stride` and the walk carries `w` (the live runner's clock, in
        milliseconds), the bound is real time instead, so the body can follow what a player's screen shows at any
        pace of the world, and while a tick computes: it earns `stride` tiles a real second, keeps at most one
        second's walking while it stands (which a body that hasn't walked since the possess has), and a walk
        spends a tile for a tile. p["stride"] = [the last such walk's w, what it kept after it, in 1000ths of a
        tile]. A clock that went back earns nothing. A walk with no `w` keeps the bound above."""
        tick, p = self.state["tick"], self.state["player"]
        if a["asleep"]:
            return self._receipt(a, eid, "walk", False, "asleep")
        if (tick >= a["sleep_tick"] or a["needs"]["fatigue"] >= 1000) and not self._free(a):  # free-body: no bedtime
            return self._receipt(a, eid, "walk", False, "bedtime")  # the world walks it home, as for any act
        frm = self.tile(a)  # space-1: its first step sets out from where it stands in the place, not the anchor
        stride = self._stride()
        if stride and w is not None:
            then, kept = p.get("stride", [w, stride * 1000])
            kept = min(kept + stride * max(0, w - then), stride * 1000)
            pos = step_toward(frm, to, kept // 1000)
            p["stride"] = [w, kept - 1000 * (abs(pos[0] - frm[0]) + abs(pos[1] - frm[1]))]
        else:
            now = tick * SUB + f
            then, kept = p.get("walk", [now, WALK * SUB])
            kept = min(kept + WALK * (now - then), WALK * SUB)
            pos = step_toward(frm, to, kept // SUB)
            p["walk"] = [now, kept - SUB * (abs(pos[0] - frm[0]) + abs(pos[1] - frm[1]))]
        was, place = a["place"], place_at(self.map, pos)
        a["place"], a["route"], a["at"], a["activity"] = place, None, pos, "visit"
        # hold-2: in a holding world the hold is what keeps the body where it was walked, for the one hour every act
        # buys. walk-1's own three-hour stand would outlast it and hand nothing back (the AI playtest, tick 82 to 94)
        grant = self._agenda_take(a, "roam")
        self._agenda_put(a, grant, {"do": "roam", "target": None, "event": eid,
                                    "left": IDLE_TICKS if self._hold() else DEFAULT_STEP_TICKS})
        mid = self._emit("moved", "rule", a["id"], {"from": frm, "pos": pos, "place": place}, [eid])
        if place != was:
            if late:  # this tick's perception cache (L2): it is seen where it now stands
                if a["id"] in self._occupancy.get(was, []):
                    self._occupancy[was].remove(a["id"])
                if place is not None:
                    insort(self._occupancy[place], a["id"])
            for q in list(p.get("asks", [])):  # it walked away from whoever was asking: declined (talk-1 §2.4)
                self._settle_ask(q, 0, [eid])
        return mid
