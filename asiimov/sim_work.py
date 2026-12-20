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
  Side work (step 5a, the goods stake's `side` key; Steering 2026-12-10 22:29Z and 23:45Z). Any working adult may work
  any source by the rules above, and is paid only by what the unit makes there (no wage away from its workplace). The
  source's own trade comes first: a villager of that trade counts only its own trade's bodies and the player's held one
  when it asks for room, and when it takes a spot past `room` the side worker who came last gives it up. A held body
  is never moved by rule. Until a mind chooses side work (a menu act, step 8) a rule takes it up (_side_kind): see
  there. Each body that starts on a source logs it (`took_up`, the source), and one back at its own bench after one
  logs `left`; so the log names the source each body at work stands by.
"""
from .goods import SOURCE_WORDS, count_words
from .sim_base import DEFAULT_STEP_TICKS, STEP_TICKS, WORKPLACE
from .worldmap import REACH, near, own_tiles, place_at


class Work:
    def _work(self) -> dict | None:
        """The goods stake's work key, or None: a world where a unit of work is done at the workplace."""
        return (self.state.get("stakes", {}).get("goods") or {}).get("work")

    def _side(self) -> bool:
        """Whether a villager may work another trade's source (step 5a, the goods stake's `side` key)."""
        g = self._goods()
        return bool(g and g.get("side") and g.get("work"))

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
        """The simulation prunes expired places as it checks room. A view supplies the live ids without pruning."""
        return self._source_available(r, a, [i for i, _ in self._at_source(r)])

    def _source_available(self, r: dict, a: dict, by: list) -> bool:
        """Own-trade workers, including the player's body, may displace an unheld side worker."""
        row = self._work()["sources"][r["kind"]]
        if r.get("stock", 1) <= 0:
            return False
        if a["id"] in by or len(by) < row["room"]:
            return True
        return self._side() and a["role"] == row["job"] and any(self._yields(i, a, r) for i in by)

    def _yields(self, i: int, a: dict, r: dict) -> bool:
        """A player may take over a rule's side job, never an unrelated worker's reservation."""
        worker = self.state["agents"][i]
        if self._possessed(worker) or worker["role"] == a["role"]:
            return False
        return not self._possessed(a) or (worker.get("side") == r["kind"] and worker.get("src") == r["id"])

    def _pack_full_for(self, a: dict, kind: str) -> bool:
        """A full pack must not reserve a work spot at the expense of someone who can use it."""
        good = self._work()["sources"][kind].get("good")
        return good is not None and not self._can_make(a, good)

    def _beside_source(self, a: dict, r: dict) -> bool:
        return near(self.tile(a), r["at"], REACH)

    # ------------------------------------------------------------------ step 5a: side work, the rule's fallback
    def _side_kind(self, a: dict, activity: str, place: str) -> str | None:
        """The kind of another trade's source villager `a` works this tick by rule (step 5a), or None; a change is
        logged (`side`: the kind, or None when it goes back). Only an idle maker at its own work in a work hour, well
        and not held; farmers, guards and traders never leave by rule (Steering 2026-12-11 02:32Z: the any-adult path
        for an input it can't pay for, tried at 23:45Z Q3, made hunger worse and went to 5b). A maker is idle when
        every good it makes is at its hold with the stall at its cap (stopped), or when it has the input for none of
        them (starved). It takes up an open source whose good is short:
          - first an input it lacks, while the stall asks more than the posted price for it or it can't pay for it;
          - then the good the stall asks most over its posted price for;
          - then a field plot while food costs more than the year's base price.
        Once there it stays while that holds: for an input of its own, until it holds its target of it (_target);
        else while it is still idle and the stall is under its cap (food: still dear). Then it goes back. Engine 158
        (F-B): first, a villager of another trade out to do promised work (`hired`) works its source's kind at its
        work hours, as the rule's side work is done (_hire_kind)."""
        cur = a.get("side")
        kind = self._hire_kind(a, activity) or self._side_pick(a, activity, place, cur)
        if kind != cur:
            if kind is None:
                a.pop("side")
            else:
                a["side"] = kind
            self._emit("side", "rule", a["id"], {"kind": kind},
                       [a["plan_event"]] if a.get("plan_event") is not None else [])
        return kind

    def _hire_kind(self, a: dict, activity: str) -> str | None:
        """Engine 158 (F-B): the kind of the source a villager of another trade is out to work for a promise
        (Contracts._hire_of), at its work hours, well and not held; None for its own trade's kind (it works there as
        its trade does) and otherwise."""
        h = a.get("hired")
        if h is None or activity != "work" or a["role"] in ("child", "elder") or self._possessed(a) \
                or str(a["id"]) in self.state.get("sick", {}).get("ill", {}) or self._hire_of(a) is None:
            return None
        r = self.source(h["source"])
        return None if r is None or r["kind"] == self._source_kind(a["role"]) else r["kind"]

    def _side_pick(self, a: dict, activity: str, place: str, cur: str | None) -> str | None:
        if (activity != "work" or place != WORKPLACE[a["role"]] or a["role"] in ("child", "elder")
                or self._possessed(a) or str(a["id"]) in self.state.get("sick", {}).get("ill", {})):
            return None
        items, stall, wear = self._goods()["items"], self.state["goods_stall"], self._wear() or {}
        its, own = self._goods_made(a["role"]), self._source_kind(a["role"])
        if not its:  # makers only (Steering 2026-12-11 02:32Z): farmers, guards and traders never leave by rule
            return None
        takes = lambda g: wear.get(g, {}).get("takes", {})  # noqa: E731
        free = [g for g in its if a["inv"][g] < items[g]["hold"] or stall[g]["stock"] < self._stall_cap(g)[0]]
        lacks = {m for g in free for m, k in takes(g).items() if a["inv"][m] < k}
        stopped = bool(its) and not free
        starved = bool(free) and all(any(a["inv"][m] < k for m, k in takes(g).items()) for g in free)
        uses = {g for g, row in items.items() if row["use"] == "work" and a["role"] in row["users"]
                and row["maker"] != a["role"] and self._lacks(a, self._need_of(g))}
        poor = {g for g in sorted(lacks) if a["inv"]["coin"] < self._good_price_now(g)}  # an input it can't pay for
        best = None
        for kind, row in sorted(self._work()["sources"].items()):
            if kind == own or not any(r["kind"] == kind and self._open(r, a) for r in self.state["sources"]["list"]):
                continue
            good = row.get("good")
            if good is None:  # a field plot: food
                if not its:
                    continue
                on = (stopped or starved) and bool(self._year()) and self._price_now() > self._year()["prices"][0]
                key = (2, 0)
            else:
                mine = good in uses or good in lacks
                over = self._good_price_now(good) - items[good]["price"]
                if cur == kind:
                    on = (mine and a["inv"][good] < min(items[good]["hold"], self._target(a, good))) or (
                        (stopped or starved) and stall[good]["stock"] < self._stall_cap(good)[0])
                else:
                    on = (stopped or starved) and (over > 0 or good in poor)  # an idle maker: the stall's want, or its own input
                key = (0 if mine else 1, -over)
            if on and (best is None or key < best[0]):
                best = (key, kind)
        return None if best is None else best[1]

    def _player_source_work(self, a: dict, step: dict | None) -> bool:
        """Whether a player's explicit `work` step may take up an open source of their own trade."""
        ev = step.get("event") if step is not None else None
        return (step is not None and step["do"] == "work"
                and step is a["override"] and ev is not None and self.events[ev].origin == "player")

    def _source_now(self, a: dict, step: dict | None, at_work: bool) -> tuple[bool, dict | None]:
        """(whether a's work this tick is work at a source, the source that takes it or None). The player's body on
        its work_at step: the source it named, while it stands beside it. A villager at work whose trade has a kind:
        the one it worked last while that is open, else the first open one by id. Engine 158 (F-B): a villager out to
        do promised work (`hired`, _hired_source) works its source, while there."""
        hired = self._hired_source(a, step)
        if hired is not None:
            return True, hired if self._open(hired, a) else None
        if step is not None and step["do"] == "work_at":
            r = self.source(step["source"])
            return True, r if r is not None and self._beside_source(a, r) and self._open(r, a) else None
        side = a.get("side")  # step 5a: a villager at the place of the source it took up works one of that kind
        if side and step is None and a["activity"] == "work" and a["place"] == self._work()["sources"][side]["place"]:
            last = self.source(a.get("src"))
            if last is not None and last["kind"] == side and self._open(last, a):
                return True, last
            return True, next((r for r in self.state["sources"]["list"] if r["kind"] == side and self._open(r, a)), None)
        kind = self._source_kind(a["role"]) if at_work else None
        if kind is None:
            return False, None
        if self._possessed(a) and (not self._player_source_work(a, step) or self._pack_full_for(a, kind)):
            return True, None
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
            if self._side() and len(by) > row["room"]:  # step 5a: its own trade's worker takes the spot of the side worker who came last
                del by[max(n for n, (i, _) in enumerate(by) if self._yields(i, a, r))]
        else:
            mine[1] = self.state["tick"]
        if a.get("src") != r["id"]:  # progress is work done at this source: none comes along from another, or from
            a["src"], a["work_progress"] = r["id"], 0  # the body's own trade (a held guard's half-done watch cuts no wood)
            if self._side():  # step 5a: the log names the source each body at work stands by
                self._emit("took_up", "rule", a["id"], {"source": r["id"]},
                           [a["plan_event"]] if a.get("plan_event") is not None else [])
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
            step = a["override"] or {}
            if self._hired_source(a, a["override"]) is r:
                self._hired_unit(a, r, food)  # Engine 158 (F-B): a unit of promised work
            elif food and step.get("do") == "work_at" and step.get("for") is not None and step["source"] == r["id"]:
                self._worked_for(a, r, food, step)  # Engine 157 (P1-1): a unit worked for someone else
            elif food:
                a["inv"]["food"] += food
                self._emit("produce", "rule", a["id"], {"food": food, "source": r["id"]}, [a["plan_event"]])
                if a["role"] == "farmer" or a.get("side") == r["kind"]:  # step 5a: a side worker sells as a farmer does
                    self._farmer_sells(a)
        self._wear_unit(a, row["effort"], r)  # step 3a: the unit wears the tools it was done with
        return None

    # ------------------------------------------------------------------ Engine 157 (P1-1): work for someone else
    def _worked_for(self, a: dict, r: dict, food: int, step: dict):
        """Engine 157 (P1-1, plan 02 F2, §3.1: Rodelu thanked the player for covering a field nobody covered, as no
        object said who had worked for whom): a unit of food worked at source `r` on a work_at that named whom it
        is for (`for`). The food lands in the worker's hands, as all work's does (carrying is real), as a `produce`
        that names its source and `for`, citing the work_at act; no rule sells it (the worker hands it on, or
        not). The worker notes it; the one it is for, there and awake, notes it too and holds it as a claim
        (`worked_for`), which the relay passes on as any; and a give of food by the worker to them that day cites
        it (_worked_for_cite)."""
        b = self.state["agents"][step["for"]]
        a["inv"]["food"] += food
        pid = self._emit("produce", "rule", a["id"], {"food": food, "source": r["id"], "for": b["id"]}, [step["event"]])
        where = SOURCE_WORDS[r["kind"]]["name"]
        self._note(a["id"], f"worked {where} for {b['name']}: {food} food")
        if not b["asleep"] and self._near(a, b):
            self._worked_for_told(a, b, pid)
        self._work_counted(a, r, pid, b["id"])  # Engine 158 (F-B): toward a promise of this work its body owes

    # ------------------------------------------------------------------ Engine 158 (F-B): promised work
    def _hired_source(self, a: dict, step: dict | None) -> dict | None:
        """The source of the work `a` is out to do this tick (`hired`, Contracts._hire_of), or None: at that source's
        place, on the rule's walk there for it (an open clause's `go`) or at work there with no step of its own, and
        never a body a player holds but on that walk (a held body's own work is its player's: work_at `for`)."""
        h = a.get("hired")
        if h is None or self._hire_of(a) is None:
            return None
        r = self.source(h["source"])
        if r is None or a["place"] != self._work()["sources"][r["kind"]]["place"]:
            return None
        if step is not None and step.get("do") == "go" and "contract" in h and step.get("vow") == [h["contract"], h["clause"]]:
            return r
        return r if step is None and a["activity"] == "work" and not self._possessed(a) else None

    def _hired_unit(self, a: dict, r: dict, food: int):
        """A unit of the work `a` is out to do is done at source `r`: its food lands in the worker's hands, as all
        work's does (carrying is real), as a `produce` that names the source and the clause (`contract`, `clause`),
        citing the decision to keep it (its `weighed` or `resolved`) and the walk there, or the `mend_due` of making it
        good; no rule sells it (_farmer_sells is skipped: it is owed on, Contracts._follow_on); the worker notes it, and
        it counts (Contracts._work_did). A unit may make no food (the year's yield that day), and still counts."""
        h, (rec, i, c, bid) = a["hired"], self._hire_of(a)
        if bid is None:
            ov = a["override"] or {}
            cid, parents = rec["id"], [c["weighed"]] + ([ov["event"]] if ov.get("vow") == [rec["id"], i] else [])
        else:
            cid, i, parents = self.events[bid].data["contract"], self.events[bid].data["clause"], [h["event"]]
        a["inv"]["food"] += food
        pid = self._emit("produce", "rule", a["id"], {"food": food, "source": r["id"], "contract": cid, "clause": i},
                         parents)
        b = self.state["agents"][h["for"]]
        self._note(a["id"], f"worked {SOURCE_WORDS[r['kind']]['name']} for {b['name']}: {food} food")
        self._work_did(a, pid)

    def _worked_for_told(self, a: dict, b: dict, pid: int):
        """Engine 157 (P1-1): `b` learns that `a` worked for it (the `produce` `pid`): there as it was made, or (lane
        I's hand-over, Talk._give) handed its food. Once a `produce` (`worked_for_me`, the ones it knows of): its note,
        and a `worked_for` claim about `a` (relay-2a's first-hand claim, which moves no trust)."""
        known = b.setdefault("worked_for_me", [])
        if pid in known:
            return
        known.append(pid)
        where = SOURCE_WORDS[self.source(self.events[pid].data["source"])["kind"]]["name"]
        self._note(b["id"], f"{a['name']} worked {where} for me")
        self._claim(b, a, "worked_for", pid, where)

    def _worked_for_cite(self, a: dict, b: dict) -> list[int]:
        """Engine 157 (P1-1): the `produce` events of today in which `a` worked for `b` (`for`), oldest first: what a
        give of food from `a` to `b` cites, so the food handed on is known for what it is (lane I wires it at the top
        of Talk._give). Read from an index over the log, built forward from the last event read; not world state."""
        from .sim_base import TICKS_PER_DAY
        ix = self.__dict__.get("_worked_for_ix")
        if ix is None or ix[0] is not self.events or ix[1] > len(self.events):
            ix = self.__dict__["_worked_for_ix"] = [self.events, 0, {}]
        for e in self.events[ix[1]:]:
            if e.kind == "produce" and "for" in e.data:
                ix[2].setdefault((e.actor, e.data["for"]), []).append(e.id)
        ix[1] = len(self.events)
        day = self.state["tick"] // TICKS_PER_DAY
        return [i for i in ix[2].get((a["id"], b["id"]), ()) if self.events[i].tick // TICKS_PER_DAY == day]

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
    def _do_work_at(self, a: dict, eid: int, action: str, target, sid=None):
        """work_at: the player's body starts work at the source it names, whatever its trade, and works there (as
        long as an activity's step lasts) while it stands beside it. Engine 156 (P0-5): or the source `sid` its
        `work` beside one means (Player._work_here); the receipt is the `work` act's, `as` "work_at", and all else is
        work_at's."""
        here = sid is not None
        sid = self.events[eid].data["source"] if sid is None else sid
        r, ex = self.source(sid) if self._work() else None, {"source": sid}
        if r is None:
            return self._receipt(a, eid, action, False, "nothing there", extra=ex)
        row = self._work()["sources"][r["kind"]]
        ex = {"source": sid, "kind": r["kind"], **({"as": "work_at"} if here else {})}
        why = ("not in reach" if not self._beside_source(a, r) else
               "nothing left" if r.get("stock", 1) <= 0 else
               "no room" if not self._open(r, a) else
               "all you can carry" if "good" in row and not self._can_make(a, row["good"]) else None)
        if why:
            return self._receipt(a, eid, action, False, why, extra=ex)
        fr = self.events[eid].data.get("for")  # Engine 157 (P1-1): whom its yield is for (only a work_at names one)
        grant = self._agenda_take(a, "work_at")
        self._agenda_put(a, grant, {"do": "work_at", "target": None, "source": sid, "event": eid,
                                    "left": STEP_TICKS.get("work", DEFAULT_STEP_TICKS),
                                    **({"for": fr} if fr is not None else {})})
        a["activity"] = "work"
        return self._receipt(a, eid, action, True, "started",
                             extra={**ex, "effort": row["effort"], **({"for": fr} if fr is not None else {})})

    def _work_view(self, a: dict) -> dict | str | None:
        """Active source progress, a waiting reason at the workplace, or neither."""
        step = a["override"]
        if a["activity"] != "work" or a["route"] or a["asleep"]:
            return None
        if step and step["do"] == "work_at":
            r = self.source(step["source"])
            if r is None:
                return None
            if self._pack_full_for(a, r["kind"]):
                return "full"
            if not r.get("stock", 1):
                return "empty"
        elif self._player_source_work(a, step) and a["place"] == WORKPLACE.get(a["role"]) and self._own_hours(a):
            kind = self._source_kind(a["role"])
            if kind is None:
                return None
            if self._pack_full_for(a, kind):
                return "full"
            r = self.source(a.get("src"))
            if r is None or r["kind"] != kind or a["id"] not in self.working_at(r) or not r.get("stock", 1):
                stocked = [s for s in self.state["sources"]["list"] if s["kind"] == kind and s.get("stock", 1)]
                if any(self._source_available(s, a, self.working_at(s)) for s in stocked):
                    return None  # a spot opened after this body's turn
                return "busy" if stocked else "empty"
        else:
            return None
        return {"source": r["id"], "kind": r["kind"], "progress": a["work_progress"] if a.get("src") == r["id"] else 0,
                "of": self._work()["sources"][r["kind"]]["effort"]}
