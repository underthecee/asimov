"""things-1 (B3): Sim's ledger of unique things, and the acts on them.

A part of Sim (asiimov/sim.py). The kinds of things are the table in asiimov/things.py. The methods were moved here
whole from sim.py on 2026-12-03; the log and every prompt are byte for byte what they were.
"""
from .goods import JOBS
from .things import FIXTURES, GROWN, THINGS
from .worldmap import REACH, SEE, near, own_tiles, place_at
from .sim_base import TICKS_PER_DAY, WORKPLACE, _is_int


class Things:
    # ------------------------------------------------------------------ things-1 (B3): one ledger of things
    def thing(self, tid) -> dict | None:
        """The record of thing `tid`, or None: {id, kind, at, holder}, exactly one of `at` and `holder` set."""
        for r in self.state.get("things", {}).get("list", []):
            if r["id"] == tid:
                return r
        return None

    def carried(self, aid: int) -> list[dict]:
        """What villager `aid` carries, in id order."""
        return [r for r in self.state.get("things", {}).get("list", []) if r["holder"] == aid]

    def beside(self, a: dict, r: dict, n: int | None = None) -> bool:
        """Whether the body can touch thing `r` (B1.3 for things): it lies on the body's tile or the next one,
        at time `n` in SUBths, or at the sim-time being resolved."""
        return r["at"] is not None and near(self._tile_now(a) if n is None else self.tile_n(a, n), r["at"], REACH)

    def sees_thing(self, a: dict, r: dict) -> bool:
        """Whether the body sees thing `r` where it lies (B1.4, Steering 2026-11-23 22:03Z): a thing inside a
        place shows only to a body in that place or beside it; one in the open, to a body within SEE tiles.
        (A fixture is a map feature and is always drawn: the view lists it whatever this says.)"""
        if r["at"] is None:
            return False
        place = place_at(self.map, r["at"])
        if place is not None:
            return a["place"] == place or near(self.tile(a), r["at"], REACH)
        return near(self.tile(a), r["at"], SEE)

    def thing_owner(self, a: dict, r: dict) -> bool:
        """Whether a fixture is the body's to use: anyone's, or the one at its own workplace or home."""
        own = THINGS[r["kind"]]["own"]
        if own is None:
            return True
        place = place_at(self.map, r["at"])
        return place == (WORKPLACE.get(a["role"]) if own == "work" else a["home"])

    def _new_thing(self, kind: str, at: list) -> dict:
        th = self.state["things"]
        r = {"id": th["next"], "kind": kind, "at": list(at), "holder": None}
        th["next"] += 1
        th["list"].append(r)
        return r

    def _grow(self, day: int) -> tuple[list, dict]:
        """What the ground makes: each growing kind is brought back to its count in its place. Every free
        tile of the place has a keyed score (stream `things:<kind>:<day>`, index: the tile's number among the
        place's own tiles) and the lowest scores grow, so a tile's score never depends on what else lies or
        stands anywhere (T22). Returns the new records and, by kind, the stream it read."""
        cfg, made, draws = self.state["stakes"]["things"], [], {}
        taken = {tuple(r["at"]) for r in self.state["things"]["list"] if r["at"] is not None}
        for kind in GROWN:
            place = THINGS[kind]["grows"][0]
            tiles = own_tiles(self.map, place)
            lying = sum(1 for r in self.state["things"]["list"]
                        if r["kind"] == kind and r["at"] is not None and place_at(self.map, r["at"]) == place)
            want = cfg["grows"][kind] - lying
            if want <= 0:
                continue
            stream = f"things:{kind}:{day}"
            free = [k for k, at in enumerate(tiles) if tuple(at) not in taken]
            for k in sorted(free, key=lambda k: (self.rng.at(stream, k, 0, 999999), k))[:want]:
                taken.add(tuple(tiles[k]))
                made.append(self._new_thing(kind, tiles[k]))
            draws[kind] = {"stream": stream}
        return made, draws

    def _make_things(self, eid: int):
        """B3.3, genesis at the first possess: every fixture on its tile (the stall, a bench at each workplace,
        a bed in each home) and the first growth, in one `things` event that lists them all."""
        cfg = self.state["stakes"]["things"]
        if not (_is_int(cfg.get("carry")) and cfg["carry"] >= 0 and set(cfg.get("grows", ())) == set(GROWN)
                and all(_is_int(n) and n >= 0 for n in cfg["grows"].values())):
            raise ValueError(f"things: carry and a count for each of {GROWN} ({cfg!r})")
        self.state["things"] = {"next": 0, "list": [], "event": None}
        homes = sorted({a["home"] for a in self.state["agents"]})
        made = []
        for kind in FIXTURES:
            where, (dx, dy) = THINGS[kind]["stands"]
            # a bench at each workplace that has one: a trade of the work key (goods.JOBS) works at its sources
            for place in {"work": sorted(set(WORKPLACE.values()) - {row["place"] for row in JOBS.values()}),
                          "home": homes}.get(where, [where]):
                ax, ay = self.map["places"][place]["anchor"]
                at = [ax + dx, ay + dy]
                made.append(self._new_thing(kind, at if place_at(self.map, at) == place else [ax, ay]))
        grown, draws = self._grow(self.state["tick"] // TICKS_PER_DAY)
        self.state["things"]["event"] = self._emit(
            "things", "rule", None, {"things": [{"id": r["id"], "kind": r["kind"], "at": r["at"]} for r in made + grown],
                                     "draws": draws}, [eid])

    def _grow_things(self):
        """B3.3, growth at dawn: a `grew` event listing what the ground made, when it made anything."""
        grown, draws = self._grow(self.state["tick"] // TICKS_PER_DAY)
        if grown:
            self._emit("grew", "rule", None, {"things": [{"id": r["id"], "kind": r["kind"], "at": r["at"]} for r in grown],
                                              "draws": draws}, [self.state["things"]["event"]])

    def _do_thing(self, a: dict, eid: int, action: str, target):
        """things-1: the player takes, puts down, uses or hands over a thing. Each success is a rule event
        citing the act (`took`, `dropped`, `used`, `handed`) and a receipt citing that; each refusal a receipt
        with its reason. A fixture's use is the verb done there, by that verb's own rule and receipt."""
        tid = self.events[eid].data["thing"]
        r, ex = self.thing(tid), {"thing": tid}
        if r is None:
            return self._receipt(a, eid, action, False, "nothing there", extra=ex)
        kind = r["kind"]
        row, held, ex = THINGS[kind], r["holder"] == a["id"], {"thing": tid, "kind": kind}
        cap = self.state["stakes"]["things"]["carry"]
        if action == "take":
            why = ("already carried" if held else "not in reach" if not self.beside(a, r) else
                   "can't be carried" if not row["carry"] else "hands full" if len(self.carried(a["id"])) >= cap else None)
            if why:
                return self._receipt(a, eid, action, False, why, extra=ex)
            ev = self._emit("took", "rule", a["id"], {**ex, "from": r["at"]}, [eid])
            r["at"], r["holder"] = None, a["id"]
            return self._receipt(a, eid, action, True, "took", extra=ex, parents=[ev])
        if action == "drop":
            if not held:
                return self._receipt(a, eid, action, False, "not carried", extra=ex)
            at = self._tile_now(a)
            ev = self._emit("dropped", "rule", a["id"], {**ex, "at": at}, [eid])
            r["at"], r["holder"] = at, None
            return self._receipt(a, eid, action, True, "dropped", extra=ex, parents=[ev])
        if action == "hand":
            agents = self.state["agents"]
            if not held:
                return self._receipt(a, eid, action, False, "not carried", extra=ex)
            if not (0 <= target < len(agents)) or target == a["id"]:
                return self._receipt(a, eid, action, False, "unknown target", extra=ex)
            b, ex = agents[target], {**ex, "to": target}
            why = ("target not here" if not self._near(a, b) else "target asleep" if b["asleep"] else
                   "target hands full" if len(self.carried(target)) >= cap else None)
            if why:
                return self._receipt(a, eid, action, False, why, extra=ex)
            ev = self._emit("handed", "rule", a["id"], ex, [eid])
            r["holder"] = target
            rid = self._receipt(a, eid, action, True, "handed", extra=ex, parents=[ev] + self._price_cause())
            gift = row["words"]["gift"]  # a gift, by give_food's rule: the receiver warms to the giver and may stop to think
            rel = self._met(b, a["id"])
            rel["affinity"] = min(1000, rel["affinity"] + self._gift_warmth(row["worth"]))
            rel["cause"] = rid
            self._met(a, target)
            self._note(a["id"], f"gave {gift} to {b['name']}")
            self._note(target, f"{a['name']} gave me {gift}")
            self._claim(b, a, "gave", rid, gift)
            self._occasion(b, "gift", 400 + b["traits"]["agreeableness"] // 4, a["id"], rid, gift)
            self._close_contact(a, b, rid)
            return rid
        use = row["use"]  # action == "use"
        why = ("not in reach" if not (held or self.beside(a, r)) else "no use" if use is None else
               "not yours" if not held and not self.thing_owner(a, r) else None)
        if why:
            return self._receipt(a, eid, action, False, why, extra=ex)
        if "verb" in use:  # a fixture: the verb done here, held to what the body is offered as any act of it is
            self._weigh(a, self._landing, eid, use["verb"], None)
            pend = self.player_pending.pop(a["id"], None)
            return self._apply_act(a, *pend) if pend is not None else None
        ev = self._emit("used", "rule", a["id"], {**ex, "food": use["food"]}, [eid])
        self.state["things"]["list"].remove(r)  # used up: a thing goes only here (B3.3)
        a["inv"]["food"] += use["food"]
        return self._receipt(a, eid, action, True, "picked", extra={**ex, "food": use["food"]}, parents=[ev])
