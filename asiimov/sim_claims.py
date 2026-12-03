"""relay-1 (plan/relay-1-spec.md): Sim makes, passes and delivers claims, and holds a tell.

A part of Sim (asiimov/sim.py). The claims' words, and what a claim record is, are asiimov/claims.py. The seams a
later bet builds on are here: _new_claim, _pass, _errand_free. The methods were moved here whole from sim.py on
2026-12-03; the log and every prompt are byte for byte what they were.
"""
from .claims import (
    SHOWN_ANSWER, SHOWN_DAY, line as claim_line, said as claim_said, words as claim_words, cut as cut_quote,
)
from .memory import named_people
from .sim_base import OCCASION_TICKS, SAY_MAX, TICKS_PER_DAY, _is_int, _quotable, offer_empty, offer_side

# relay-1 (R12): how a tell ended, as the answer's tail states it to the one who asked for it
TELL_ENDED = {"told": " You told {who} what {asker} asked you to pass on.",
              "lapsed": " You never got to tell {who} what {asker} asked you to pass on."}


def listed(names: list) -> str:
    """Names as a sentence lists them: "A", "A and B", "A, B and C"."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class Claims:
    # ------------------------------------------------------------------ relay-1: claims, and a tell held
    def _relay(self) -> dict | None:
        """relay-1: this world's `relay` stake (claims.RELAY's parameters), or None: no claim is made or passed, no
        prompt has a `tell` field or a "told" section, and the log is what it was."""
        return self.state.get("stakes", {}).get("relay")

    def claims(self, a: dict, about=None) -> list[dict]:
        """relay-1 (R6, R6a): the claims `a` holds, newest first, each with its id; `about` cuts them to those
        about any of these ids. The one reader: the prompts' "told" section, the talk pairs and any later
        perception layer read claims through here. The records are a's own state: read them, don't change them."""
        about = None if about is None else set(about)
        return sorted((c for c in a.get("claims", []) if about is None or about & set(c["about"])),
                      key=lambda c: (-c["tick"], -c["id"]))

    def _has_met(self, a: dict) -> set:
        """relay-1: whom `a` has met: its family and everyone it has a relationship with."""
        return set(self.state["families"][a["family"]]["members"]) | {int(k) for k in a["relationships"]}

    def _line_people(self, a: dict, sp: dict, text: str, view: dict) -> tuple[list, str]:
        """relay-1 (R5, R7): the villagers a line names, as its listener `a` knows them: the ids it has met or sees
        here, and one fact each for the answer's tail, so its words can match what the engine will hold. A bare
        first name several villagers share means those of them it knows."""
        agents = self.state["agents"]
        known = self._has_met(a) | {p["id"] for p in view["present"]}
        ids, facts = [], []
        for group in named_people(text, agents, sp["id"]):
            cands = sorted(group - {a["id"], sp["id"]})
            mine = [i for i in cands if i in known]
            for i in mine:
                if i not in ids:
                    ids.append(i)
                    facts.append(f" You know {agents[i]['name']}.")
            if not mine and len(cands) == 1:
                facts.append(f" You have never met {agents[cands[0]]['name']}.")
        return ids[:3], "".join(facts[:3])

    def _told_lines(self, a: dict, kind: str, who: int | None = None, line: int | None = None, named=()) -> list[str]:
        """relay-1 (R7): the claims a prompt shows. An answer's: up to 3 about the speaker `who` or anyone its line
        names, but for the line being answered (the `said` event `line`, which the tail quotes). A plan's or a
        reflection's: up to 2 about people it met in the last day, or heard in the last day about someone it has
        never met. Newest first, each an engine-written line with its source, which says so while its holder has
        never met the one it is about."""
        tick, agents = self.state["tick"], self.state["agents"]
        if not a.get("claims"):
            return []
        met = self._has_met(a)
        if kind == "answer":
            shown = [c for c in self.claims(a, {who, *named}) if c["origin"] != line][:SHOWN_ANSWER]
        else:
            seen = {int(k) for k, r in a["relationships"].items() if r.get("last", -1) > tick - TICKS_PER_DAY}
            shown = [c for c in self.claims(a) if seen & set(c["about"])
                     or (c["by"] not in met and c["tick"] > tick - TICKS_PER_DAY)][:SHOWN_DAY]
        return [claim_line(c, {i: agents[i]["name"] for i in (c["by"], c["from"])}, TICKS_PER_DAY, c["by"] not in met)
                for c in shown]

    def _claim(self, w: dict, by: dict, k: str, eid: int, x: str = "", text: str | None = None):
        """relay-1 (R2): what a player's body said or did to villager `w` becomes a claim `w` holds, first-hand: kind
        `k` with its detail `x`, the words said where there are any (cut to the stake's first length), and event `eid`
        as its cause, its id and its origin. Nothing for a villager's own line or act, and nothing in a world
        without the stake."""
        if self._relay() is not None and self._possessed(by) and w["id"] != by["id"]:
            self._new_claim(w, by, k, eid, x, text)

    def _new_claim(self, w: dict, by: dict, k: str, eid: int, x: str = "", text: str | None = None) -> bool:
        """The one writer of a first-hand claim: `w` holds that `by` (any body, R6a) said or did `k` to it, with
        event `eid` as its cause. Who may make one is the caller's rule (_claim: in relay-1, a player's body only).
        Returns whether `w` took it into what it holds."""
        about, quote = [by["id"]], ""
        if text is not None:
            quote = cut_quote(_quotable(text, SAY_MAX), self._relay()["quote"][0])
            known = self._has_met(w)
            for group in named_people(text, self.state["agents"], by["id"]):
                for i in sorted(group - {w["id"], by["id"]}):  # a shared first name: those of them the hearer knows
                    if i not in about and (len(group) == 1 or i in known) and len(about) < 5:
                        about.append(i)
        return self._hold_claim(w, {"id": eid, "origin": eid, "by": by["id"], "to": w["id"], "k": k, "x": x,
                                    "quote": quote, "about": about, "from": by["id"], "tick": self.state["tick"],
                                    "hops": 0, "what": claim_words(k, x, by["name"], w["name"], 0)})

    def _hold_claim(self, a: dict, c: dict) -> bool:
        """`a` takes claim `c` into what it holds: one claim per origin, the one with fewer hops, then the fresher
        (R9), and at most the stake's `keep`, the oldest going first but never one held for an open tell. A claim
        that goes takes the record of how its tells ended with it (R12)."""
        cs = a.setdefault("claims", [])
        old = next((o for o in cs if o["origin"] == c["origin"]), None)
        if old is not None:
            if (old["hops"], -old["tick"]) <= (c["hops"], -c["tick"]):
                return False
            cs.remove(old)
        cs.append(c)
        held = {r["origin"] for r in a.get("relays", [])}
        while len(cs) > self._relay()["keep"]:
            drop = next((o for o in cs if o["origin"] not in held and o is not c), None)
            if drop is None:
                break
            cs.remove(drop)
        if "relayed" in a:  # R12: how a tell ended is kept as long as its claim is
            kept = {o["origin"] for o in cs}
            a["relayed"] = [d for d in a["relayed"] if d["origin"] in kept]
            if not a["relayed"]:
                del a["relayed"]
        return True

    def _pass(self, y: dict, x: dict, c: dict, eid: int, relay: bool = False) -> bool:
        """`y` tells `x` its claim `c`, in event `eid` (a talk, or a tell's `told`): `x` holds it one hop on, its
        quote cut for that hop and, two hops out, the one it was first said to no longer named (R3). A claim
        delivered for a tell (`relay`) keeps its quote whole: it is carried on purpose. The one place a claim is
        taken up from another villager: returns whether `x` now holds it (False: it held one as good already)."""
        agents, q = self.state["agents"], self._relay()["quote"]
        h = c["hops"] + 1
        new = {"id": eid, "origin": c["origin"], "by": c["by"], "to": c["to"], "k": c["k"], "x": c["x"],
               "quote": c["quote"] if relay else cut_quote(c["quote"], q[min(h, len(q) - 1)]),
               "about": list(c["about"]), "from": y["id"], "tick": self.state["tick"], "hops": h,
               "what": claim_words(c["k"], c["x"], agents[c["by"]]["name"], agents[c["to"]]["name"], h),
               **({"relay": 1} if relay else {})}
        asked = f", as {agents[c['by']]['name']} asked" if relay else ""
        about = "" if c["by"] in self._has_met(x) else f" about {agents[c['by']]['name']}, whom I've never met"
        self._note(x["id"], f"{y['name']} told me{about}{asked}: {claim_said(new)}")
        took = self._hold_claim(x, new)
        if took and c["k"] in ("broke", "late"):  # contract-1 (R4 left this to (e)): a broken word heard of counts with
            self._heard_word(x, new, eid)         # the hearer, and so does hearing it was made good
        return took

    def _gossip(self, y: dict, x: dict, tick: int) -> dict | None:
        """relay-1 (R3): the one claim `y` may pass to `x` in a talk: about a third party, not on its last hop, and
        not one `x` holds as well or better already; the one `y` holds for a tell first, then its most recent. A
        claim about the player's body may reach anyone, met or not, so word of it can get somewhere before it does
        (Steering 2026-12-03 04:35Z); one about anyone else only someone who has met them. `x`'s credulity decides
        whether it takes it up, on a keyed draw, as for a thief."""
        rl, known = self._relay(), self._has_met(x) | {self.state.get("player", {}).get("agent")}
        mine = {o["origin"]: o["hops"] for o in x.get("claims", [])}
        held = {r["origin"] for r in y.get("relays", [])}
        cands = [c for c in y.get("claims", [])
                 if c["hops"] + 1 < len(rl["quote"]) and c["by"] not in (x["id"], y["id"]) and c["to"] != x["id"]
                 and c["by"] in known and mine.get(c["origin"], len(rl["quote"])) > c["hops"] + 1]
        if not cands:
            return None
        c = max(cands, key=lambda c: (c["origin"] in held, c["tick"], c["id"]))
        roll = self.rng.at(f"cred:{x['id']}:{y['id']}:claim:{c['origin']}", tick, 0, 999)
        return c if roll < x["cognition"]["credulity"] else None

    def _tell_no(self, a: dict, whom, c: dict | None, shown=(), named: bool = False) -> str | None:
        """relay-1 (R5, R10): why `a` can't take on telling `whom` its claim `c`, or None. The target exists, isn't
        `a`, the one the claim is about or a player's body, and is someone `a` has met or stands with (or stood with
        as it was asked: `shown`, those its prompt offered, one of whom may have set off since); it takes on at most
        the stake's `a_day` tells per player per day. And it isn't telling them already: a tell to someone it holds
        an open tell to, for the same body, is the same promise said again ("Not yet, I will"), so nothing new is
        taken on and none of the day's cap is used. Only a call that names its claim (`named`: the verb's, R6) may
        add a second message for them, and then only a claim it isn't already carrying to them."""
        agents = self.state["agents"]
        if c is None:
            return "no claim"
        if not (_is_int(whom) and 0 <= whom < len(agents)) or whom in (a["id"], c["by"]) or self._possessed(agents[whom]):
            return "unknown target"
        if any(r["to"] == whom and r["for"] == c["by"] and (not named or r["origin"] == c["origin"])
               for r in a.get("relays", [])):
            return "already telling"
        if whom not in self._has_met(a) and whom not in shown and not self._together(a, agents[whom]):
            return "not met"
        if self._tells_today(a, c["by"]) >= self._relay()["a_day"]:
            return "too many tells"
        return None

    def _tell_claim(self, a: dict, line: dict | None, whom) -> dict | None:
        """relay-1: what a tell holds when `a`, answering a body's line to it (the claim `line`), names `whom`: that
        body's latest line in this conversation that names `whom`, and with no such line the one being answered. So
        "tell B I said hi", then "will you?", passes on the first line and not the question (Steering 2026-12-03
        05:30Z). The conversation: the body's lines to `a`, each said while the talk window of the one before was
        still open (OCCASION_TICKS), as far back as `a` still holds them. A line names those its claim is about."""
        if line is None:
            return None
        said = sorted((c for c in a["claims"] if c["k"] == "said" and c["hops"] == 0 and c["by"] == line["by"]
                       and (c["tick"], c["id"]) < (line["tick"], line["id"])), key=lambda c: (-c["tick"], -c["id"]))
        talk = [line]  # newest first
        for c in said:
            if c["tick"] + OCCASION_TICKS <= talk[-1]["tick"]:
                break
            talk.append(c)
        return next((c for c in talk if whom in c["about"][1:]), line)

    def _tells_today(self, a: dict, by: int) -> int:
        """relay-1 (R10): the tells `a` has taken today for what body `by` said or did."""
        day, n = a.get("tell_day", {}).get(str(by), (-1, 0))
        return n if day == self.state["tick"] // TICKS_PER_DAY else 0

    def _open_tells(self, a: dict, sp: dict) -> str:
        """relay-1 (R11): the fact, for an answer's tail, of the tells `a` still holds for speaker `sp`: who it has
        not yet told. Empty when it holds none."""
        agents, names = self.state["agents"], []
        for r in a.get("relays", []):
            if r["for"] == sp["id"] and agents[r["to"]]["name"] not in names:
                names.append(agents[r["to"]]["name"])
        return f" You have not yet told {listed(names)} what {sp['name']} asked you to pass on." if names else ""

    def _ended_tells(self, a: dict, sp: dict) -> str:
        """relay-1 (R12): the fact, for an answer's tail, of how the tells `a` took for speaker `sp` ended, for as
        long as it holds the claim each was about: whom it told, and whom it never got to tell. One fact a person:
        someone it still holds an open tell to is stated by R11 alone, and otherwise the tell to them that ended
        last speaks. Its own note of an ending is the last of its day and seldom stays in "# Earlier"; this is the
        world's record, so "did you tell them?" has a true answer on any later day."""
        agents = self.state["agents"]
        still = {r["to"] for r in a.get("relays", []) if r["for"] == sp["id"]}
        last = {}
        for d in a.get("relayed", []):  # in the order they ended
            if d["for"] == sp["id"] and d["to"] not in still:
                last.pop(d["to"], None)
                last[d["to"]] = d["end"]
        out = ""
        for end, words in TELL_ENDED.items():
            names = [agents[i]["name"] for i, e in last.items() if e == end]
            if names:
                out += words.format(who=listed(names), asker=sp["name"])
        return out

    def _end_tell(self, a: dict, r: dict, end: str):
        """relay-1 (R12): the tell `r` that `a` held has ended (`told` or `lapsed`): it stays on its holder as
        {to, for, origin, end}, one per claim and person, until that claim is dropped (_hold_claim)."""
        done = [d for d in a.get("relayed", []) if (d["to"], d["origin"]) != (r["to"], r["origin"])]
        a["relayed"] = done + [{"to": r["to"], "for": r["for"], "origin": r["origin"], "end": end}]

    def _tell(self, a: dict, whom: int, c: dict, parents) -> int:
        """relay-1 (R5): `a` takes it on itself to tell `whom` its claim `c` (checked: _tell_no). The engine holds it
        from here: a `tell` event, an open relay in a's state, and an errand in its free time (_tell_due)."""
        agents, tick = self.state["agents"], self.state["tick"]
        tid = self._emit("tell", "rule", a["id"], {"to": whom, "claim": c["id"], "for": c["by"]}, [*parents, c["id"]])
        a.setdefault("relays", []).append({"to": whom, "origin": c["origin"], "for": c["by"], "event": tid, "tick": tick})
        if "relayed" in a:  # R12: taken on again, its earlier end no longer speaks for this claim and person
            a["relayed"] = [d for d in a["relayed"] if (d["to"], d["origin"]) != (whom, c["origin"])]
            if not a["relayed"]:
                del a["relayed"]
        a.setdefault("tell_day", {})[str(c["by"])] = [tick // TICKS_PER_DAY, self._tells_today(a, c["by"]) + 1]
        self._note(a["id"], f"said I would pass {agents[c['by']]['name']}'s words on to {agents[whom]['name']}")
        return tid

    def _do_tell(self, a: dict, eid: int, action: str, target):
        """The verb `tell` as any loop calls it (R6, R6a): tell(whom, claim). `target` is whom, or {"to": whom,
        "claim": id}; with no claim named it is what an answer's `tell` would hold, were the last line a player said
        to `a` the one answered (_tell_claim)."""
        whom, cid = (target.get("to"), target.get("claim")) if isinstance(target, dict) else (target, None)
        mine = self.claims(a)
        c = next((c for c in mine if c["id"] == cid), None) if cid is not None else \
            self._tell_claim(a, next((c for c in mine if c["k"] == "said" and c["hops"] == 0), None), whom)
        why = self._tell_no(a, whom, c, named=cid is not None)
        if why is not None:
            return self._receipt(a, eid, "tell", False, why)
        return self._tell(a, whom, c, [eid])

    def _errand_free(self, a: dict) -> bool:
        """Whether a's time is its own for a rule's errand: no step running, outside a work block, not sick, and
        never a player's body."""
        return not (a["override"] or self._possessed(a) or self._in_work_block(a)
                    or str(a["id"]) in self.state.get("sick", {}).get("ill", {}))

    def _tell_due(self, a: dict):
        """relay-1 (R5): the errand of a tell `a` holds, as a rule's one-off like a supply run: in its own free time
        only (no step running, outside a work block, not sick, never a player's body), once a day for each, once its
        target is up, it goes to where the target is, within the stake's step_ticks."""
        rl = self._relay()
        if rl is None or not a.get("relays") or not self._errand_free(a):
            return
        day = self.state["tick"] // TICKS_PER_DAY
        for r in a["relays"]:
            b = self.state["agents"][r["to"]]
            if r.get("tried") == day or b["asleep"]:
                continue
            eid = self._emit("tell_due", "rule", a["id"], {"to": b["id"], "for": r["for"]}, [r["event"]])
            # as a supply run: a running intent is paused, not dropped, and resumes when the errand ends
            a["override"] = {"do": "tell", "target": b["id"], "left": rl["step_ticks"], "event": eid, "relay": r["event"]}
            return

    def _told(self, y: dict, x: dict, eid: int, relay: int) -> int | None:
        """relay-1 (R5): `y` delivers the tell it holds (the relay its `tell` event `relay` opened) to `x`, now that
        the two stand together: a `told` event, the claim in x's hands whole, with its source ("y, as the player
        asked"), and the relay closed. `eid`: the errand or the talk they met in."""
        r = next((r for r in y.get("relays", []) if r["event"] == relay), None)
        if r is None:
            return None  # delivered already, in a talk the two had while the errand ran
        c = next(c for c in y["claims"] if c["origin"] == r["origin"])
        y["relays"].remove(r)
        if not y["relays"]:
            del y["relays"]
        self._end_tell(y, r, "told")
        if (y["override"] or {}).get("relay") == relay and y["override"]["event"] != eid:
            y["override"] = None  # a talk pair delivered it: its errand has nowhere to go
        tid = self._emit("told", "rule", y["id"], {"to": x["id"], "claim": c["id"], "for": r["for"]}, [eid, relay])
        self._pass(y, x, c, tid, relay=True)
        self._note(y["id"], f"told {x['name']} what {self.state['agents'][r['for']]['name']} asked me to pass on")
        self._met(y, x["id"])
        self._met(x, y["id"])
        return tid

    def _lapse(self, a: dict):
        """relay-1 (R5): at its bedtime a day or more after it took a tell on, `a` hasn't delivered it: a `lapsed`
        event and a note for the reflection it is about to write. What a broken promise costs is a later bet's."""
        tick, agents = self.state["tick"], self.state["agents"]
        for r in [r for r in a.get("relays", []) if tick - r["tick"] >= TICKS_PER_DAY]:
            a["relays"].remove(r)
            self._end_tell(a, r, "lapsed")
            self._emit("lapsed", "rule", a["id"], {"to": r["to"], "for": r["for"]}, [r["event"]])
            self._note(a["id"], f"never got to tell {agents[r['to']]['name']} what {agents[r['for']]['name']} asked "
                                "me to pass on")
        if "relays" in a and not a["relays"]:
            del a["relays"]

    def _ask_claim(self, a: dict, t: dict, action: str, eid: int, yes: bool, origin: str, price=None):
        """relay-1 (R2): an ask for food and its answer, as a claim. A player's own ask is one the villager it asked
        holds; a villager's ask that the player itself answered (agree or decline: origin "rule") is one that
        villager holds. A roll on the body's own nature is no act of the player's."""
        buy = action == "buy_from"
        if self._possessed(a):
            self._claim(t, a, ("bought_" if buy else "asked_") + ("yes" if yes else "no"), eid, str(price) if buy else "")
        elif self._possessed(t) and origin == "rule":
            self._claim(a, t, ("buy_" if buy else "ask_") + ("met" if yes else "refused"), eid)

    def _offer_claim(self, t: dict, sp: dict, off: dict, how: str, eid: int):
        """relay-1 (R2): a keyed offer and its answer ("yes", "no", or "gone": the offerer left first), as a claim
        the one it was put to holds."""
        gw, ww = off["words"]
        if off.get("later"):  # contract-1: an offer with a promise in it, in the words its prompt used
            g, w = self._terms(gw, ww, off["later"], False)
            return self._claim(t, sp, ("offer_" if g else "want_") + how, eid, f"{g} for {w or 'nothing'}" if g else w)
        if offer_empty(gw):
            self._claim(t, sp, "want_" + how, eid, offer_side(ww))
        else:
            self._claim(t, sp, "offer_" + how, eid, f"{offer_side(gw)} for {offer_side(ww)}")
