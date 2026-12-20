"""The player's body: possession, the hold, and the player's acts from the wire to a receipt.

A part of Sim (asiimov/sim.py). The verbs themselves are rows of asiimov/verbs.py; _player's own checks stay
hand-written here (moving them to the table is a later change, and only if every receipt stays identical). The
methods were moved here whole from sim.py on 2026-12-03; the log and every prompt are byte for byte what they were.
"""
import json
from collections import defaultdict

from .verbs import (
    ANSWER_ACTS, GIFTS, GO_ACTS, HAIL_ACTS, HAND_ACTS, INSTANT_STEPS, OFFER_ACTS, PERSON_STEPS, PLAYER_ACTIONS,
    BUY_ACTS, GOODS_ACTS, RATED_ACTS, SAY_ACTS, SETTLE_ACTS, STALL_ACTS, THING_ACTS, VERBS, WALK_ACTS, WORK_ACTS, cost as verb_cost,
    CHEST_ACTS, COUNT_ACTS,
)
from .worldmap import on_map
from . import contracts as _contracts  # Engine 157's seam LATER_GOODS, read where it is used (no_engine_157 patches it)
from .contracts import COUNT_MAX, COUNTS, later_ok
from .sim_typed import typed_gift
from .sim_base import IDLE_TICKS, SAY_MAX, SUB, TALK_MOVES, TICKS_PER_DAY, _is_int, offer_empty, offer_side_ok


# (verbs.py, the player's alone and never a mind's: GO_ACTS, the player walks its body to a named place and
# stays a while (go-to-1); WALK_ACTS, it steps its body to a tile (walk-1); HAIL_ACTS, it calls to a villager
# walking by within sight, who stops (reach-1). PLAYER_ACTIONS: what a player's act may name.)

# Engine 156 (P0-4, plan 02 F12; seams, each patchable back to 155 in conftest's `no_engine_156`). ASKS_LAPSE: an act
# declines only the asks of the one it names (_weigh); every other ask stands until its hour, and one nobody answered
# lapses "no answer" (Talk._lapses, _settle_ask: no claim, note or occasion). A say-back still closes on any act.
ASKS_LAPSE = True
# Engine 156 (P0-5, plan 02 F1, p2: `work` typed in the field walked a trader to the market): the body's `work` beside
# an open source it can work (the test the view offers `work_at` by, _work_here) is work there (Work._do_work_at,
# its receipt `as` "work_at"); elsewhere `work` goes to its trade's workplace, as before. A seam: False for 155.
WORK_HERE = True


def act_cost(action: str) -> int:
    """How long a player's act holds the body, in SUBths of a tick (time-1b, B2.3): its row's cost in the verb
    table (verbs-1), a sim-minute for most and nothing for words, an answer to an ask, a call, or a walk (which
    walking speed bounds)."""
    return verb_cost(action)


class Player:
    # ------------------------------------------------------------------ the player's acts as the tick takes them
    def _play(self, late=()):
        """The tick's fixed point for player acts (E4): those that arrived before the tick, then late ones
        in recorded order. Never dispatched to the mind, no mind event: applied from the recorded act."""
        players, self.player_pending = self.player_pending, {}
        assert not set(players) & set(self.pending), "a possessed body never has a mind request and a player act"
        for aid in sorted(players):
            self._apply_act(self.state["agents"][aid], *players[aid])
        for act in late:
            if self.late_act(act) is None:
                raise ValueError("a late act for a body whose mind is being asked belongs to the next tick")

    def takes_late(self, act: dict | None = None) -> bool:
        """Whether a late act can join this tick: not while the possessed body's own mind request is in
        flight (the idle hand-back); nor a line once the body has said its line this tick; nor (time-1b) an
        act that would find the body still held by the one before it (a plan's next step sent on the last
        one's receipt). Then it waits for the next tick."""
        p = self.state.get("player")
        if p is None or p["agent"] in self.pending:
            return False
        action = (act or {}).get("action")
        if action in SAY_ACTS or act is None:
            return p["agent"] not in self._acted
        return not act_cost(action) or self.state["tick"] * SUB + act.get("f", 0) >= p.get("busy", 0)

    def late_act(self, act: dict) -> int | None:
        """A player act that arrived during this tick, applied at the fixed point (E4). Returns its event id,
        or None if it can't join (see takes_late), in which case nothing is logged."""
        if not self.takes_late(act):
            if "player" not in self.state:
                raise ValueError("act: no body is possessed")
            return None
        if act.get("kind") != "act":
            raise ValueError(f"only an act can arrive late, not {act.get('kind')!r}")
        return self._player({k: v for k, v in act.items() if k != "late"}, late=True)

    def take(self, act: dict) -> int:
        """time-1a (B2.2): a player action that arrives between ticks is recorded the moment it arrives, and a
        walk moves the body then, instead of at the start of the tick's step. This is step()'s own first loop
        run early, in the same order: step() skips what was taken, so the actions must head its list as they
        were given here, and a batch run, a replay or a resume that hands step() the same list makes the same
        events. Any other act is recorded now and resolved in the step, as before. Returns the action's event."""
        if act.get("late"):
            raise ValueError("take: a late act joins a running tick (late_act); it isn't taken before one")
        self._begin()
        eid = self._player(act)
        self._taken.append(json.loads(json.dumps(act)))
        return eid

    # ------------------------------------------------------------------ player
    def _possessed(self, a: dict) -> bool:
        return self.state.get("player", {}).get("agent") == a["id"]

    def _of_player_act(self, event: int | None) -> bool:
        """Whether an event is a receipt for a player's act: its parent is the act, on the act's tick or on a
        later one (an override step keeps the act as its holder event). By ancestry in the log, which resume
        reloads, so it holds across snapshots. typed-acts: or for the act a reading of the player's own line sent."""
        if event is None or self.events[event].kind != "receipt" or not self.events[event].parents:
            return False
        p = self.events[self.events[event].parents[0]]
        return p.kind == "act" and p.origin == "player" or p.kind == "mind_yesno" or typed_gift(p) is not None

    def _idle(self, a: dict) -> bool:
        """The possessed body has had no order (possess or act) for IDLE_TICKS: its own mind deliberates
        again until the next order (joon, 2026-11-09, on the idle-body card). free-body: never, where the hold
        is free: the body is its player's until the release."""
        return not self._free_hold() and self.state["tick"] - self.state["player"]["order"] >= IDLE_TICKS

    def _hold(self) -> bool:
        """hold-1: whether this world holds a possessed body for its player (its stakes hold `hold`)."""
        return "hold" in self.state.get("stakes", {})

    def _free_hold(self) -> bool:
        """free-body: whether this world's hold is free (its `hold` stake holds `free`)."""
        return bool(self.state.get("stakes", {}).get("hold", {}).get("free"))

    def _free(self, a: dict) -> bool:
        """free-body (joon 2026-12-10: "the action planning and forcing is something that should be removed"): `a`
        is the body a player holds in a world whose hold is free. The world starts nothing for it and ends nothing:
        the hold has no hour (_idle), so its own mind, plan, habit and errands author nothing until the release; it
        has no bedtime, so it is never walked home or put to sleep and no act of the player's is refused for the
        hour; and it is awake from the possess on (_rouse). Its needs run on as any body's, and it still eats what
        it carries when hungry."""
        return self._free_hold() and self._possessed(a)

    def _rouse(self, a: dict, cause: int):
        """free-body: a sleeping body a player holds free gets up where it lies: a `wake` citing what woke it (the
        possess, or the sleep its own reflection, out when the player took it, landed as). No plan is asked: the
        day is the player's. What a day's plan would be cited for (work's produce, a habit's step once it is
        released) cites this wake: a body taken before its first morning has no plan event at all."""
        if a["asleep"]:  # A reflection landing after possession finds the player already awake.
            a["asleep"] = False
            a["activity"] = "home"
        # its own clock is kept: the day it was woken into ends at the bedtime its own morning would have set
        a["sleep_tick"] = max(self.state["tick"], a["wake_tick"]) + self._awake_ticks(a)
        a["plan_event"] = self._emit("wake", "rule", a["id"], {"place": a["place"], "free": 1}, [cause])

    @staticmethod
    def _awake_ticks(a: dict) -> int:
        """How long `a`'s own day is, from its waking to its bedtime."""
        return (1440 - a["rhythm"]["sleep_need_min"]) // 10

    def _own_hours(self, a: dict) -> bool:
        """free-body (Steering 2026-12-10 14:08Z): whether `a` is in its own waking hours. Anyone else is, awake;
        a body held free has no bedtime to end its work, so at its workplace it makes its goods or its wage only in
        the hours its own day would have had (from its own morning to the bedtime _bed_tick counts to), and outside
        them it stands there and makes nothing. Without this a body left at work would earn all night."""
        return not self._free(a) or self._bed_tick(a) - self.state["tick"] <= self._awake_ticks(a)

    def _bed_near(self, b: dict) -> bool:
        """Whether `b` is in its last waking hour, when no errand sets off to it (relay-3b E, G2). free-body: a
        body a player holds free has no bedtime, so never."""
        return b["sleep_tick"] is not None and not self._free(b) \
            and b["sleep_tick"] - self.state["tick"] <= TICKS_PER_DAY // 24

    def _bed_tick(self, a: dict) -> int:
        """The tick `a`'s day ends at: its bedtime. free-body: a body a player holds free past its own has none the
        world enforces; its day is counted to the hour that bedtime next falls on."""
        bed, tick = a["sleep_tick"], self.state["tick"]
        if self._free(a) and bed <= tick:
            bed += ((tick - bed) // TICKS_PER_DAY + 1) * TICKS_PER_DAY
        return bed

    def _held(self, a: dict) -> bool:
        """hold-1: `a` is the possessed body and the player gave it an order (possess or any act, a walk step
        too) within IDLE_TICKS, in a world that holds: nothing of the body's own starts. Its plan, habit and
        intent author nothing (_act); after an hour with no order all is as it was before hold-1 (_idle)."""
        return self._hold() and self._possessed(a) and not self._idle(a)

    def _refuse_acts(self, a: dict, why: str):
        for eid, action, _ in self._acts.pop(a["id"], []):
            self._receipt(a, eid, action, False, why)

    def _player_deliberate(self, a: dict, occupancy: dict):
        """The possessed body's line for this tick, where a mind's deliberation would be filed; it is applied
        in _commit, in _order. Since time-1b only words wait for the tick like this (one line a tick): every
        other act lands as it is recorded (_land)."""
        (eid, action, target), *rest = self._acts.pop(a["id"])
        self._acted.add(a["id"])
        for e2, a2, _ in rest:
            self._receipt(a, e2, a2, False, "one act per tick")
        self._weigh(a, occupancy, eid, action, target)

    def _weigh(self, a: dict, occupancy: dict, eid: int, action: str, target):
        """A player act held to what a mind's deliberation would be held to: its view, situation and offer
        are a deliberation request's. Leaves what to apply in player_pending, or a failed receipt."""
        if action in ANSWER_ACTS:  # held to no offer: an ask it can answer is checked in _answer
            self.player_pending[a["id"]] = (eid, action, target, list(ANSWER_ACTS), [target])
            return
        # It moved on without answering: its nature does. Not on a line said (say-3, Steering 10:57Z): words
        # aren't an answer, so a spoken "no" can't be overridden by the roll; the ask waits for agree or decline,
        # another act, or its hour.
        # talk-1 (design §2.4): an active player who moves on has declined, so its nature no longer gives for it.
        # Engine 156 (P0-4, ASKS_LAPSE): only the asks of the one the act names; the rest stand until their hour.
        aimed = self.events[eid].data.get("target")
        for q in (list(self.state["player"].get("asks", [])) if action not in SAY_ACTS + HAIL_ACTS else []):
            if ASKS_LAPSE and q["action"] != "sayback" and q["asker"] != aimed:
                continue
            self._settle_ask(q, 0, [eid])
        if action in GO_ACTS + SAY_ACTS + HAIL_ACTS + THING_ACTS + OFFER_ACTS + SETTLE_ACTS + GOODS_ACTS:  # no offer, cooldown or people: checked when applied
            self.player_pending[a["id"]] = (eid, action, target, [], [])
            return
        if action in RATED_ACTS and self.state["tick"] < a["cooldown_until"]:
            self._receipt(a, eid, action, False, "cooldown")
            return
        view = self._view(a, occupancy, reach=True)
        if a["occasion"]:  # what a deliberation's situation would say; shown to the player as the occasion
            view["occasion"] = {k: a["occasion"].get(k) for k in ("why", "who", "detail")}
        view["offer"] = self._offer(a, view)
        self._situation(a, view, "deliberate")  # fills view["people"]; may cut a crowd, as for a mind
        offer = view["offer"] = self._offer(a, view)
        if action in RATED_ACTS and action in offer:
            a["cooldown_until"] = self.state["tick"] + 12
        self.player_pending[a["id"]] = (eid, action, target, offer, view["people"])

    def _apply_act(self, a: dict, eid: int, action: str, target, offer: list, people: list):
        """A player act, with the checks a mind's reply schema would have made, then the mind's own path."""
        row = VERBS[action]
        if "mind" not in row["who"]:  # the player's alone (an answer, go_to, a line, a call): held to no offer
            return getattr(self, row["handler"])(a, eid, action, target)
        here = self._work_here(a) if action == "work" and action in offer else None
        if here is not None:  # Engine 156 (P0-5): work where it stands, at the source beside it
            return self._do_work_at(a, eid, action, None, sid=here["id"])
        if action not in offer:
            self._receipt(a, eid, action, False, "not offered", extra={"offer": offer})
        elif action in PERSON_STEPS and target not in people:
            self._receipt(a, eid, action, False, "unknown target")
        else:
            self._resolve(a, {"action": action, "target": target if action in PERSON_STEPS else None}, eid)
            if action in INSTANT_STEPS + GIFTS:
                self._keep(a, self.state["agents"][target], eid)

    # ------------------------------------------------------------------ the player's act, checked and put to the body
    def _player(self, act: dict, late: bool = False):
        kind = act["kind"]
        if kind == "possess":
            aid = act["agent"]
            if not (_is_int(aid) and 0 <= aid < len(self.state["agents"])):
                raise ValueError(f"possess: no agent {aid!r}")
            if "player" in self.state:  # re-possessing moves the body
                self._release()
            eid = self._emit("possess", "player", aid, {"agent": aid})
            self.state["player"] = {"agent": aid, "event": eid, "order": self.state["tick"]}
            self._own_word_back(aid)  # Phase 4 step 1: its own word comes back with the body (Review of #251, F1)
            if "things" in self.state.get("stakes", {}) and "things" not in self.state:
                self._make_things(eid)  # things-1 (B3.4): they appear at the first possess, and never without one
            if self._free_hold() and self.state["agents"][aid]["asleep"]:
                self._rouse(self.state["agents"][aid], eid)  # free-body: the body is up from the possess on
            return eid
        if kind == "release":
            if "player" not in self.state:
                raise ValueError("release: no body is possessed")
            return self._release()
        if kind == "act":
            if "player" not in self.state:
                raise ValueError("act: no body is possessed")
            action, target = act["action"], act.get("target")
            if action not in PLAYER_ACTIONS or not (target is None or _is_int(target)):
                raise ValueError(f"act: bad action {action!r} or target {target!r}")
            place, text = act.get("place"), act.get("text")
            if (action in SAY_ACTS) != (text is not None) or action in SAY_ACTS and not (
                    _is_int(target) and isinstance(text, str) and 0 < len(text) <= SAY_MAX and text.strip()
                    and text.isprintable()):
                raise ValueError(f"act: say takes a target and 1-{SAY_MAX} printable characters, and only say does")
            move, price = act.get("move"), act.get("price")
            if (move is not None or price is not None) and not (
                    action in SAY_ACTS and isinstance(move, str) and move in TALK_MOVES and (move == "wants_to_buy_food") == (price is not None)
                    and (price is None or _is_int(price) and price >= 0)):
                raise ValueError(f"act: a move goes only on say, one of {sorted(TALK_MOVES)}; a buy carries its price")
            if (action in GO_ACTS) != (place is not None) or action in GO_ACTS and \
                    (target is not None or not isinstance(place, str) or place not in self.map["places"]):
                raise ValueError(f"act: go_to takes a place on the map and only go_to does ({action!r}, {place!r})")
            if action in HAIL_ACTS and not _is_int(target):
                raise ValueError(f"act: hail takes a target ({target!r})")
            thing = act.get("thing")  # things-1: the id of the thing a take, drop, use or hand names
            if (action in THING_ACTS) != (thing is not None) or action in THING_ACTS and not (
                    _is_int(thing) and thing >= 0 and (_is_int(target) if action in HAND_ACTS else target is None)):
                raise ValueError(f"act: {action!r} names a thing by its id, hand also its target, and nothing else does "
                                 f"({thing!r}, {target!r})")
            give, want = act.get("give"), act.get("want")  # deal-1: the two sides of an offer
            later = act.get("later")  # contract-1: what each side promises for later, and when it falls due
            if later is not None and not (action in OFFER_ACTS and self._contract_params() is not None
                                          and later_ok(later, TICKS_PER_DAY, self._later_counts(), self._work_route())):
                raise ValueError("act: later goes only on an offer, in a world whose stakes hold contracts: "
                                 f"{{give, want, due}}, counts of food and coin (Engine 157: and of the world's goods), "
                                 f"due at noon or dusk (Engine 158: and work, with the contracts key `work` on) "
                                 f"({later!r})")
            if (action in OFFER_ACTS) != (give is not None or want is not None) or action in OFFER_ACTS and not (
                    _is_int(target) and offer_side_ok(give, self._counts()[2:]) and offer_side_ok(want, self._counts()[2:])
                    and not (offer_empty(give) and offer_empty(want) and later is None)):
                raise ValueError(f"act: {action!r} names a target and two sides, give and want, each counts of food and "
                                 f"coin (and of the world's goods, if it has any) and thing ids, not both empty, and "
                                 f"nothing else does ({give!r}, {want!r})")
            good = act.get("good")  # economy-1 step 3a: the good an act at the goods stall names, by its id
            if action in BUY_ACTS and good is not None and "split" in (self._goods() or {}):
                # step 3b: where a maker makes two goods, a buy from it may name which
                if not (_is_int(target) and isinstance(good, str) and good in self._goods()["items"]):
                    raise ValueError(f"act: {action!r} names a maker and may name one of the world's goods by its id "
                                     f"({good!r}, {target!r})")
            elif (action in STALL_ACTS) != (good is not None) or action in STALL_ACTS and not (
                    target is None and isinstance(good, str) and (not self._goods() or good in self._goods()["items"])):
                raise ValueError(f"act: {action!r} names one of the world's goods by its id and nothing else does "
                                 f"({good!r}, {target!r})")
            source = act.get("source")  # make-work-real: the source a work_at names, by its id
            if (action in WORK_ACTS) != (source is not None) or action in WORK_ACTS and not (
                    target is None and _is_int(source) and source >= 0):
                raise ValueError(f"act: {action!r} names a source by its id and nothing else does ({source!r}, {target!r})")
            fr = act.get("for")  # Engine 157 (P1-1): the villager a work_at's yield is for, by id (Work._work_source)
            if fr is not None and not (action in WORK_ACTS and _is_int(fr) and 0 <= fr < len(self.state["agents"])
                                       and fr != self.state["player"]["agent"]):
                raise ValueError(f"act: for goes only on work_at, and names another villager by id ({action!r}, {fr!r})")
            count, what = act.get("count"), act.get("what")  # Engine 157: how much a sale of food or a gift to the
            if count is not None and not (action in COUNT_ACTS and _is_int(count) and 1 <= count <= COUNT_MAX):  # village is
                raise ValueError(f"act: count goes only on {list(COUNT_ACTS)}, a whole number from 1 to {COUNT_MAX} "
                                 f"({action!r}, {count!r})")
            if what is not None and not (action in CHEST_ACTS and what in ("coin", "food")):
                raise ValueError(f"act: what goes only on {list(CHEST_ACTS)}, coin or food ({action!r}, {what!r})")
            to = act.get("to")
            if (action in WALK_ACTS) != (to is not None) or action in WALK_ACTS and not (
                    target is None and on_map(self.map, to)):
                raise ValueError(f"act: walk takes a tile on the map, [x, y], and only walk does ({action!r}, {to!r})")
            w = act.get("w")  # stride-1: a walk's real time, the runner's clock in milliseconds; the runner's stamp
            if w is not None and not (action in WALK_ACTS and _is_int(w) and w >= 0):
                raise ValueError(f"act: w is a walk's real time in whole milliseconds, and only a walk carries it "
                                 f"({action!r}, {w!r})")
            f = act.get("f", 0)  # time-1a (B2.1): its time inside the tick, t = tick + f/SUB; the runner's stamp
            if not (_is_int(f) and 0 <= f < SUB) or f < self._f:
                raise ValueError(f"act: f is a whole number of {SUB}ths of the tick, from 0 to {SUB - 1}, and never "
                                 f"earlier than the act before it ({f!r} after {self._f})")
            self._f = f
            aid = self.state["player"]["agent"]
            data = {"action": action} if target is None else {"action": action, "target": target}
            if to is not None:
                data["to"] = list(to)
            if place is not None:
                data["place"], target = place, place  # go_to carries its place where a person act's target is
            if text is not None:
                data["text"] = text
            if thing is not None:
                data["thing"] = thing
            if good is not None and action in BUY_ACTS:
                data["good"] = good  # step 3b: the maker stays the target, the good rides beside it
            elif good is not None:
                data["good"], target = good, good  # a stall act carries its good where a person act's target is
            if source is not None:
                data["source"], target = source, source  # as a stall act's good
            if fr is not None:
                data["for"] = fr
            if count is not None:
                data["count"] = count
            if what is not None:
                data["what"] = what
            if give is not None:
                data["give"], data["want"] = give, want
            if later is not None:
                data["later"] = later
            if move is not None:  # talk-1: the chip's move, and the price the client showed for a buy
                data["move"] = move
                if price is not None:
                    data["price"] = price
            if f:
                data["f"] = f  # recorded, so batch and replay use it; left out at 0 (a paused world, a batch act)
            if w is not None:
                data["w"] = w  # recorded, as f is: batch and replay bound the walk by the same clock
            if late:
                data["late"] = True  # it arrived mid-tick and applied at the fixed point (E4); replay keeps it there
            eid = self._emit("act", "player", aid, data, [self.state["player"]["event"]])
            self.state["player"]["order"] = self.state["tick"]
            if _is_int(data.get("target")) and action not in SAY_ACTS:  # typed-acts: an act toward someone, landed or
                self._tap(self.state["agents"][aid], data["target"], None)  # refused, ends a chip's mark; a line is _say's
            if action in WALK_ACTS:  # walk-1: a step is taken as it's recorded, and isn't the tick's one act
                self._walk(self.state["agents"][aid], eid, to, late, f, w)
                return eid
            if action in SAY_ACTS and not late:  # words keep the tick's fixed point, one line a tick (see _land)
                self._acts.setdefault(aid, []).append((eid, action, target))
                self._await(aid, target, eid)
            else:
                self._land(self.state["agents"][aid], eid, action, target, f, late)
            return eid
        if kind == "fire":
            fam = self.state["families"][act["family"]]
            eid = self._emit("fire", "player", None, {"family": act["family"]})
            for m in fam["members"]:
                a = self.state["agents"][m]
                a["inv"]["food"] = 0
                a["last_food_loss_event"] = eid
                self._note(m, "a fire burned our food stores")
                self._occasion(a, "fire", 900, event=eid)
            return eid
        raise ValueError(f"unknown player action {act['kind']}")

    def _later_counts(self) -> tuple:
        """What a promised part of an offer (`later`) may count: food and coin, and with Engine 157's LATER_GOODS (P1-2)
        each of the world's goods (Deals._counts)."""
        return self._counts() if _contracts.LATER_GOODS else COUNTS

    def _work_here(self, a: dict) -> dict | None:
        """Engine 156 (P0-5): the source the player's body would work if its `work` means work here: the first by id it
        stands beside that it can work now, by the test the view offers `work_at` by (inhabitant.view: within reach,
        a pack not full for it, room or a side worker to yield). None with no such source, or the seam off."""
        if not WORK_HERE or "sources" not in self.state or not self._work() or not self._possessed(a) or a["asleep"]:
            return None
        return next((r for r in self.state["sources"]["list"]
                     if self._beside_source(a, r) and not self._pack_full_for(a, r["kind"])
                     and self._source_available(r, a, self.working_at(r))), None)

    def _do_give_chest(self, a: dict, eid: int, action: str, target):
        """Engine 157 (blueprint §2.1, the key `civic`'s `gift`; §2.9 #5): at the plaza the player's body gives the
        village the act's `count` (1 where it names none) of coin, into the village chest (state["chest"]), or with
        `what` "food" of food, into the village store (state["store"], which only a civic world holds). The gift is a
        `chest_gift` (`{coin, chest}` or `{food, store}`, the chest or the store as it now stands), the rule's as every
        receipt's is (the act is the player's), citing the act; then the act's receipt, citing it, which says what
        and how much (`what`, `count`: no `coin` key, which the ledgers would read as coin handed someone). Those awake beside
        the giver hold it as a claim (`gave_chest`), which moves no trust. Not offered in a world whose civic stake
        has no gift, or (food) no store."""
        d = self.events[eid].data
        what, n = d.get("what", "coin"), d.get("count", 1)
        civic = self.state.get("stakes", {}).get("civic") or {}
        if not civic.get("gift") or (what == "food" and "store" not in self.state):
            return self._receipt(a, eid, action, False, "not offered")
        if a["place"] != "plaza":
            return self._receipt(a, eid, action, False, "not at plaza")
        if a["inv"][what] < n:
            return self._receipt(a, eid, action, False, f"no {what} to give")
        a["inv"][what] -= n
        if what == "coin":
            self.state["chest"] = self.state.get("chest", 0) + n
            data, into = {"coin": n, "chest": self.state["chest"]}, "chest"
        else:
            self.state["store"]["food"] += n
            data, into = {"food": n, "store": self.state["store"]["food"]}, "store"
        gid = self._emit("chest_gift", "rule", a["id"], data, [eid])
        rid = self._receipt(a, eid, action, True, "gave to the village", extra={"what": what, "count": n}, parents=[gid])
        self._note(a["id"], f"gave {n} {what} to the village {into}")
        for w in self.state["agents"]:
            if w["id"] != a["id"] and not w["asleep"] and self._near(a, w):
                self._claim(w, a, "gave_chest", gid, f"{n} {what}")
        return rid

    def _unable(self, a: dict) -> str | None:
        """Why the body takes no act as it stands, between ticks: what the tick's own turn would find."""
        if a["asleep"]:
            return "asleep"
        if self._free(a):  # free-body: no bedtime
            return None
        if self.state["tick"] >= a["sleep_tick"] or a["needs"]["fatigue"] >= 1000:
            return "falling asleep" if a["place"] == a["home"] else "bedtime"
        return None

    def _land(self, a: dict, eid: int, action: str, target, f: int, late: bool):
        """time-1b (B2.3): the act lands at its own time, t = tick + f/SUB, the moment it is recorded: judged
        where the body stands and by who is there then, with its receipt at once. It holds the body for its
        cost (COST; an answer to an ask costs nothing and is never held up), and an act that finds the body
        still held is refused as "busy". This replaces the tick's one act for everything but words.

        Fallback (B2.6): a line said (`say`) still lands at its tick's fixed point, one line a tick, where it
        joins the talk path's own timing (the reply is asked for on the tick after its line; text-1, think-1,
        apart-1 and pace-2 pin that). A line that arrives while a tick runs joins that tick here, as before."""
        p, now = self.state["player"], self.state["tick"] * SUB + f
        cost = act_cost(action)
        why = self._branch.get(a["id"]) if late else self._unable(a)
        if why:
            return self._receipt(a, eid, action, False, why)
        if cost and now < p.get("busy", 0):
            return self._receipt(a, eid, action, False, "busy")
        if cost:
            p["busy"] = now + cost
        if late:
            occupancy = self._occupancy
        else:  # who has arrived where, as the step will find them: walkers are nowhere
            occupancy = defaultdict(list)
            for o in self.state["agents"]:
                if o["place"] is not None:
                    occupancy[o["place"]].append(o["id"])
        if action in SAY_ACTS:
            self._acted.add(a["id"])  # its line for this tick
        self._late, self._landing = late, occupancy
        self._weigh(a, occupancy, eid, action, target)
        pend = self.player_pending.pop(a["id"], None)
        if pend is not None:
            self._apply_act(a, *pend)
