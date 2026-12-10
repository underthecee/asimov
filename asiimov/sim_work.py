"""make-work-real step 2 (plan/economy-work-real-plan.md): work is a timed act on a thing in the world.

Behind the goods stake's `work` key (--goods-work; a world without it works as before: a unit of work at the
workplace). A part of Sim (asiimov/sim.py). The key's rows are in asiimov/goods.py (WORK_DEFAULTS).

A source is one record of state["sources"]["list"], `{id, kind, at: [x, y], stock}` (`stock` only for a kind that
holds one: a tree), on its own tile of its kind's place from the world's first tick. It is no thing of things-1:
those exist only once a player has taken a body, and a village must be able to work with nobody playing.

  Who works where. A villager at work whose trade has a source (a woodcutter, a farmer) works at one of them: the
  one it worked last while that has stock and room, else the first by id that has. With none, it stands idle this
  tick. While it works one it stands beside it (Movement.pos; derived, like a villager's slot in a place). The
  player's body works the source it was told to (the act work_at, naming the source), whatever its trade, while it
  stands beside it; walking away or any other act ends that.
  Pace. Each tick of work adds the body's work rate (Economy._work_rate) to its progress, and a unit is done at the
  source's `effort`. Nothing but time at the source moves progress, so no act repeated faster makes more, and
  progress starts from nothing at a source the body did not work last (and at its own trade's work after one).
  What a unit gives. At a source with a stock, `gives` of its good, as many as the source still holds, out of its
  stock (`made`, naming the source), while the maker holds fewer than the good's `hold` or the goods stall has room
  (a villager's unit then goes to the stall, as any maker's does). At one without (a plot), what a unit of farm work
  gives (`produce`, naming the source). A trade whose source gives a good earns by selling it: its work pays no wage.
  Regrowth. At dawn each source with a stock gains `regrow`, up to `stock` (`regrew`, when any gained).
"""
from .goods import SOURCE_WORDS, count_words
from .sim_base import DEFAULT_STEP_TICKS, STEP_TICKS
from .worldmap import REACH, near, own_tiles, place_at


class Work:
    def _work(self) -> dict | None:
        """The goods stake's work key, or None: a world where a unit of work is done at the workplace."""
        return (self.state.get("stakes", {}).get("goods") or {}).get("work")

    def source(self, sid) -> dict | None:
        """The record of source `sid`, or None."""
        ls = self.state.get("sources", {}).get("list", [])
        return ls[sid] if type(sid) is int and 0 <= sid < len(ls) else None

    def _source_kind(self, role: str) -> str | None:
        """The kind of source a trade works by rule, or None."""
        w = self._work()
        return next((k for k, row in w["sources"].items() if row["job"] == role), None) if w else None

    def _paid(self, a: dict) -> bool:
        """Whether a unit of a's trade pays the wage: not where its source gives a good it sells for its living."""
        kind = self._source_kind(a["role"])
        return kind is None or "good" not in self._work()["sources"][kind]

    def _make_sources(self):
        """Genesis: each kind's sources on tiles of its place, one for every `per` villagers of its trade (rounded
        up, one at least). Every tile of the place has a keyed score (stream `sources:<kind>`, index: the tile's
        number among the place's own tiles) and the lowest scores take a source; the place's anchor and the tiles
        beside it stay free (a bench stands there in a world with things). One `sources` event lists them."""
        work, made = self._work(), []
        self.state["sources"] = {"list": [], "event": None}
        taken = set()
        for kind, row in sorted(work["sources"].items()):  # by name: a saved log gives the rows back keys sorted (L61)
            n = sum(1 for a in self.state["agents"] if a["role"] == row["job"])
            want = max(1, -(-n // row["per"]))
            anchor = self.map["places"][row["place"]]["anchor"]
            tiles = own_tiles(self.map, row["place"])
            free = [k for k, at in enumerate(tiles) if tuple(at) not in taken and not near(at, anchor, 2)]
            picked = sorted(free, key=lambda k: (self.rng.at(f"sources:{kind}", k, 0, 999999), k))[:want]
            for k in sorted(picked):
                taken.add(tuple(tiles[k]))
                r = {"id": len(self.state["sources"]["list"]), "kind": kind, "at": list(tiles[k])}
                if "good" in row:
                    r["stock"] = row["stock"]
                self.state["sources"]["list"].append(r)
                made.append(dict(r))
        self.state["sources"]["event"] = self._emit("sources", "rule", None, {"sources": made}, [0])

    def _regrow(self):
        """Dawn: each source with a stock gains its kind's `regrow`, up to `stock`; one `regrew` event says what each
        now holds, when any gained."""
        work = self._work()
        if not work or "sources" not in self.state:
            return
        grew = {}
        for r in self.state["sources"]["list"]:
            row = work["sources"][r["kind"]]
            if "good" in row and r["stock"] < row["stock"] and row["regrow"]:
                r["stock"] = min(row["stock"], r["stock"] + row["regrow"])
                grew[str(r["id"])] = r["stock"]
        if grew:
            self._emit("regrew", "rule", None, {"sources": grew}, [self.state["sources"]["event"]])

    # ------------------------------------------------------------------ who works where, this tick
    def _at_source(self, r: dict) -> list:
        """The bodies at work on source `r`: [[villager id, the tick it last worked here], ...] for those that
        worked it this tick or the one before, in the order they came. A body at work keeps its place: nobody who
        comes later takes it (the player's body would lose a tree to whoever's turn in the tick came first)."""
        tick = self.state["tick"]
        r["by"] = [[i, t] for i, t in r.get("by", []) if t >= tick - 1]
        return r["by"]

    def working_at(self, r: dict) -> list:
        """Who is at work on source `r` as the last tick left it, by id (a view's reading; it changes nothing)."""
        return [i for i, t in r.get("by", []) if t >= self.state["tick"] - 1]

    def _source_spot(self, a: dict) -> list | None:
        """Where a villager at work on its source stands: the tile beside the source that its turn there gives it
        (west, east, north, south, by the order the bodies came), or the source's own tile where that one is not
        the place's. None when it is not at its source's place, or no longer among those at work on it."""
        r = self.source(a["src"])
        if r is None or place_at(self.map, r["at"]) != a["place"]:
            return None
        k = next((n for n, (i, _) in enumerate(r.get("by", [])) if i == a["id"]), None)
        if k is None:
            return None
        dx, dy = ((-1, 0), (1, 0), (0, -1), (0, 1))[k % 4]
        at = [r["at"][0] + dx, r["at"][1] + dy]
        return at if place_at(self.map, at) == a["place"] else list(r["at"])

    def _open(self, r: dict, a: dict) -> bool:
        """Whether source `r` can take body `a` this tick: stock left (a kind that holds one), and a's own place
        there or room for one more."""
        by = self._at_source(r)
        return r.get("stock", 1) > 0 and (any(i == a["id"] for i, _ in by)
                                         or len(by) < self._work()["sources"][r["kind"]]["room"])

    def _beside_source(self, a: dict, r: dict) -> bool:
        return near(self.tile(a), r["at"], REACH)

    def _source_now(self, a: dict, step: dict | None, at_work: bool) -> tuple[bool, dict | None]:
        """(whether a's work this tick is work at a source, the source that takes it or None). The player's body on
        its work_at step: the source it named, while it stands beside it. A villager at work whose trade has a kind:
        the one it worked last while that is open, else the first open one by id."""
        if step is not None and step["do"] == "work_at":
            r = self.source(step["source"])
            return True, r if r is not None and self._beside_source(a, r) and self._open(r, a) else None
        kind = self._source_kind(a["role"]) if at_work else None
        if kind is None:
            return False, None
        if self._possessed(a):
            return True, None  # at its trade's place, the player's body works only the source it is told to
        last = self.source(a.get("src"))
        if last is not None and last["kind"] == kind and self._open(last, a):
            return True, last
        r = next((r for r in self.state["sources"]["list"] if r["kind"] == kind and self._open(r, a)), None)
        return True, r

    def _work_source(self, a: dict, r: dict) -> str | None:
        """One tick of a's work at source `r` (see the module's text). Returns why no work was done, or None."""
        row = self._work()["sources"][r["kind"]]
        by = self._at_source(r)
        mine = next((x for x in by if x[0] == a["id"]), None)
        if mine is None:
            by.append([a["id"], self.state["tick"]])
        else:
            mine[1] = self.state["tick"]
        if a.get("src") != r["id"]:  # progress is work done at this source: none comes along from another, or from
            a["src"], a["work_progress"] = r["id"], 0  # the body's own trade (a held guard's half-done watch cuts no wood)
        if self._job_tools(a, row["job"]) is None:  # at another trade's source in a world where tools wear, the
            self._use_inputs(a)  # pace is that work's tools' (Review of #216, F1); else the day's unit of each input
            # its own trade uses, before the pace is read
        good = row.get("good")
        if good is not None and not self._can_make(a, good):
            return "all you can carry"  # it holds all it may and the stall has no room: the source keeps its stock
        a["work_progress"] += self._work_rate(a, row["job"])
        if a["work_progress"] < row["effort"]:
            return None
        a["work_progress"] -= row["effort"]
        if good is not None:
            self._make_good(a, r)
        else:
            food = self._harvest(a)
            if food:
                a["inv"]["food"] += food
                self._emit("produce", "rule", a["id"], {"food": food, "source": r["id"]}, [a["plan_event"]])
                if a["role"] == "farmer":
                    self._farmer_sells(a)
        self._wear_unit(a, row["effort"], r)  # step 3a: the unit wears the tools it was done with
        return None

    def _can_make(self, a: dict, good: str) -> bool:
        """Whether a unit of `good` has somewhere to go: a's own stock under the good's `hold`, or (a villager's)
        the goods stall under its cap."""
        if a["inv"].get(good, 0) < self._goods()["items"][good]["hold"]:
            return True
        stall = self.state.get("goods_stall", {}).get(good)
        return stall is not None and stall["stock"] < self._stall_cap(good)[0] and not self._possessed(a)

    def _work_words(self, a: dict, rate: int) -> str | None:
        """What a villager whose trade works a source that gives a good knows of its living, or None."""
        kind = self._source_kind(a["role"])
        row = self._work()["sources"][kind] if kind else None
        if not row or "good" not in row:
            return None
        mins = max(10, -(-row["effort"] // rate) * 10)
        every = f"{mins} minutes" if mins < 60 else "hour" if mins < 90 else f"{(mins + 30) // 60} hours"
        return (f"{SOURCE_WORDS[kind]['doing'].capitalize()} in the {row['place']} gives {count_words(row['good'], row['gives'])}"
                f" about every {every}; you live by selling it, at {self._good_price(row['good'])} coin each.")

    # ------------------------------------------------------------------ the player's act
    def _do_work_at(self, a: dict, eid: int, action: str, target):
        """work_at: the player's body starts work at the source it names, whatever its trade, and works there (as
        long as an activity's step lasts) while it stands beside it."""
        sid = self.events[eid].data["source"]
        r, ex = self.source(sid) if self._work() else None, {"source": sid}
        if r is None:
            return self._receipt(a, eid, action, False, "nothing there", extra=ex)
        row = self._work()["sources"][r["kind"]]
        ex = {"source": sid, "kind": r["kind"]}
        why = ("not in reach" if not self._beside_source(a, r) else
               "nothing left" if r.get("stock", 1) <= 0 else
               "no room" if not self._open(r, a) else
               "all you can carry" if "good" in row and not self._can_make(a, row["good"]) else None)
        if why:
            return self._receipt(a, eid, action, False, why, extra=ex)
        a["override"] = {"do": "work_at", "target": None, "source": sid, "event": eid, "left": STEP_TICKS.get("work", DEFAULT_STEP_TICKS)}
        a["activity"] = "work"
        return self._receipt(a, eid, action, True, "started", extra={**ex, "effort": row["effort"]})

    def _work_view(self, a: dict) -> dict | None:
        """What the player's body is working at: {source, kind, progress, of}; None when it isn't."""
        step = a["override"]
        r = self.source(step["source"]) if step and step["do"] == "work_at" else None
        if r is None:
            return None
        return {"source": r["id"], "kind": r["kind"], "progress": a["work_progress"],
                "of": self._work()["sources"][r["kind"]]["effort"]}
