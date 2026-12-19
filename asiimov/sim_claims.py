"""relay-1 (plan/relay-1-spec.md): Sim makes, passes and delivers claims, and holds a tell.

A part of Sim (asiimov/sim.py). The claims' words, and what a claim record is, are asiimov/claims.py. The seams a
later bet builds on are here: _new_claim and _pass. The methods were moved here whole from sim.py on
2026-12-03; the log and every prompt are byte for byte what they were.
"""
import re

from . import claims as claim_rules
from .claims import (
    ANSWER_NAMED, BROKEN, RANK, SHOWN_ANSWER, SHOWN_DAY, TELL_STATES, line as claim_line, said as claim_said, tell_key, words as claim_words,
    cut as cut_quote,
)
from .lexicon import third_person
from .memory import named_people
from .facts import Between, drawn_for
from .sim_base import (
    LISTEN_TICKS, OCCASION_TICKS, SAY_MAX, TICKS_PER_DAY, _clamp, _is_int, _quotable, offer_empty, offer_side,
)

# relay-3b (D; Steering 2026-12-04 07:19Z): the first answer a comer gives the one who sent for it says why it came

# relay-1 (R12): how a tell ended, as the answer's tail states it to the one who asked for it
TELL_ENDED = {"told": " You told {who} what {asker} asked you to pass on.",
              "lapsed": " You never got to tell {who} what {asker} asked you to pass on."}

# met-truth (realness check 1): the answer tail's fact for one its line names who is here and whom its listener has
# never met face to face (it had said "You know X." of them)
HERE_FACT = " {name} is here."


def listed(names: list) -> str:
    """Names as a sentence lists them: "A", "A and B", "A, B and C"."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class Claims:
    # ------------------------------------------------------------------ relay-1: claims, and a tell held
    def _relay(self) -> dict | None:
        """relay-1: this world's `relay` stake (claims.RELAY's parameters), or None: no claim is made or passed, no
        prompt has a `tell` field or a "told" section, and the log is what it was."""
        return self.state.get("stakes", {}).get("relay")

    def _last_hop(self) -> int:
        """The last hop a claim reaches in this world: the last quoted one (claims.RELAY's `quote`), or with relay-4's
        `hearsay` part, its `hops`. A claim held at it isn't passed on."""
        rl = self._relay()
        return rl["hearsay"]["hops"] if "hearsay" in rl else len(rl["quote"]) - 1

    def claims(self, a: dict, about=None) -> list[dict]:
        """relay-1 (R6, R6a): the claims `a` holds, newest first, each with its id; `about` cuts them to those
        about any of these ids. The one reader: the prompts' "told" section, the talk pairs and any later
        perception layer read claims through here. The records are a's own state: read them, don't change them."""
        about = None if about is None else set(about)
        return sorted((c for c in a.get("claims", []) if about is None or about & set(c["about"])),
                      key=lambda c: (-c["tick"], -c["id"]))

    def _has_met(self, a: dict) -> set:
        """relay-1: whom `a` knows of: its family and everyone it has a relationship with, hearsay's records too.
        The gates read this (which claims a plan shows, whom an answer may tell); the words read _met_in_person."""
        return set(self.state["families"][a["family"]]["members"]) | {int(k) for k in a["relationships"]}

    def _face(self, a: dict, b: dict):
        """met-truth (realness check 1): `a` and `b` stood face to face, whatever passed between them (an ask met with
        nothing to spare, a theft seen, a snub): each has met the other, and its record says when (Sim._met)."""
        self._met(a, b["id"])
        self._met(b, a["id"])

    def _met_in_person(self, a: dict) -> set:
        """met-truth (realness check 1): whom `a` has met face to face: its family and everyone a contact stamped
        (Sim._met). A record hearsay alone made (a thief named in gossip, a come brought, a broken word heard of)
        is someone `a` only knows of, so "whom I've never met" and "You have never met X" stay true of them."""
        return set(self.state["families"][a["family"]]["members"]) \
            | {int(k) for k, r in a["relationships"].items() if "last" in r}

    def _line_people(self, a: dict, sp: dict, text: str, view: dict, before_id: int | None = None) -> tuple[list, str, bool]:
        """relay-1 (R5, R7): the villagers a line names, as its listener `a` may be asked to tell them: the ids it
        knows of or sees here, with one fact each for the answer's tail ("You know X." of one it has met face to
        face, met-truth: "X is here." of one here it never met, none of one it only heard of), and (relay-1b, F-d)
        anyone else the line names by a name only they hold, with no fact: a stranger can be told, and the errand
        finds them. A bare first name several villagers share means those of them it knows. Last (F-f): whether
        the line names anyone at all but the two of them, be it by a first name it can't settle on one person."""
        agents = self.state["agents"]
        here = {p["id"] for p in view["present"]}
        known, met = self._has_met(a) | here, self._met_in_person(a)
        ids, facts, any_named = [], [], False
        groups = named_people(text, agents, sp["id"])
        if not any(group - {a["id"], sp["id"]} for group in groups):
            groups = self._context_people(a, sp, text, before_id=before_id) or groups
        for group in groups:
            cands = sorted(group - {a["id"], sp["id"]})
            any_named = any_named or bool(cands)
            mine = [i for i in cands if i in known]
            for i in mine:
                if i not in ids:
                    ids.append(i)
                    fact = f" You know {agents[i]['name']}." if i in met else \
                        HERE_FACT.format(name=agents[i]["name"]) if i in here else ""
                    if fact:
                        facts.append(fact)
            if not mine and len(cands) == 1 and cands[0] not in ids:
                ids.append(cands[0])
        return ids[:3], "".join(facts[:3]), any_named

    def _context_people(self, a: dict, sp: dict, text: str, before_id: int | None = None) -> list:
        """Engine 155 (sim_twoway.CONTEXT_RELAY; playtest: Rika said "Elka Oran is a very dear friend of mine.", and
        "can you tell her to come see me tomorrow?" named nobody): for a line that names no one else but refers to
        someone by "him", "her" or "them", the people `a`'s own last reply to `sp` named before `before_id`, said
        within OCCASION_TICKS (named_people's groups, as a line's are read); [] where there is no such reply or it
        named no one else."""
        from . import sim_twoway
        if not sim_twoway.CONTEXT_RELAY or not third_person(text):
            return []
        if type(before_id) is int and 0 <= before_id < len(self.events):
            tick = self.events[before_id].tick
            pool = self.events[:before_id]
        else:
            tick = self.state["tick"]
            pool = self.events
        for e in reversed(pool):
            if tick - e.tick > OCCASION_TICKS:
                break
            if e.kind == "reply" and e.actor == a["id"] and e.data.get("with") == sp["id"] \
                    and not e.data.get("apart"):
                said = e.data.get("says", "")
                return [g for g in named_people(said, self.state["agents"], a["id"])
                        if g - {a["id"], sp["id"]}] if said else []
        return []

    def _in_line_order(self, text: str, ids) -> list[int]:
        """answer-about: the people `ids` (as _line_people gives them: #ids, then full names longest first, then
        first names) in the order the line names them, by where each is first named (#id, full name, else first
        name); ties and the unfound keep their given order. Review of #170: the first two named are the line's."""
        low, agents = str(text).lower(), self.state["agents"]

        def at(i):  # the first name only where neither the #id nor the full name is in the line
            name = agents[i]["name"].lower()
            hits = [m.start() for pat in (rf"#{i}\b", rf"\b{re.escape(name)}\b") for m in [re.search(pat, low)] if m]
            if not hits:
                m = re.search(rf"\b{re.escape(name.split()[0])}\b", low)
                hits = [m.start()] if m else []
            return min(hits) if hits else len(low)
        return sorted(ids, key=at)  # sorted is stable

    def _told_lines(self, a: dict, kind: str, who: int | None = None, line: int | None = None, named=()) -> list[str]:
        """relay-1 (R7): the claims a prompt shows. An answer's: up to 3 about the speaker `who` or anyone its line
        names, but for the line being answered (the `said` event `line`, which the tail quotes). A plan's or a
        reflection's: up to 2 about people it met in the last day, or heard in the last day about someone it has
        never met. Newest first, each an engine-written line with its source, which says so while its holder has
        never met the one it is about."""
        tick, agents = self.state["tick"], self.state["agents"]
        if not a.get("claims"):
            return []
        met, face = self._has_met(a), self._met_in_person(a)  # met-truth: the gate reads the one, the words the other
        if kind == "answer":
            # answer-about (Steering 2026-12-08 00:41Z, after results/raw/realness-73): the listener's claims about
            # the people the line names (at most ANSWER_NAMED of them, by the line's order) come first, newest first,
            # then its newest claims about the speaker fill the rest. Only the newest one each was not enough: the
            # speaker's own earlier question about X is itself the newest claim about X, and it hid the news.
            # A line that names nobody shows what 73 showed.
            if claim_rules.ANSWER_ABOUT:
                them = set(list(named)[:ANSWER_NAMED])
                pool = [c for c in self.claims(a) if c["origin"] != line]
                shown = [c for c in pool if them & set(c["about"])]
                shown += [c for c in pool if who in c["about"] and c not in shown]
                shown = shown[:SHOWN_ANSWER]
            else:  # 73's rule (the earlier engines' pins set it back)
                shown = [c for c in self.claims(a, {who, *named}) if c["origin"] != line][:SHOWN_ANSWER]
        else:
            seen = {int(k) for k, r in a["relationships"].items() if r.get("last", -1) > tick - TICKS_PER_DAY}
            shown = [c for c in self.claims(a) if seen & set(c["about"])
                     or (c["by"] not in met and c["tick"] > tick - TICKS_PER_DAY)][:SHOWN_DAY]
        return [claim_line(c, {i: agents[i]["name"] for i in (c["by"], c["from"])}, TICKS_PER_DAY, c["by"] not in face)
                for c in shown]

    def _claim(self, w: dict, by: dict, k: str, eid: int, x: str = "", text: str | None = None):
        """relay-1 (R2): what a player's body said or did to villager `w` becomes a claim `w` holds, first-hand: kind
        `k` with its detail `x`, the words said where there are any (cut to the stake's first length), and event `eid`
        as its cause, its id and its origin. relay-2a (S1): so does what one villager did to another, for the kinds
        its callers name. Nothing a villager did to a player's body (the player saw it, and a body someone holds
        passes nothing on), and nothing in a world without the stake."""
        if self._relay() is not None and w["id"] != by["id"] and (self._possessed(by) or not self._possessed(w)):
            self._new_claim(w, by, k, eid, x, text)

    def _new_claim(self, w: dict, by: dict, k: str, eid: int, x: str = "", text: str | None = None) -> bool:
        """The one writer of a first-hand claim: `w` holds that `by` (any body, R6a) said or did `k` to it, with
        event `eid` as its cause. Who may make one is the caller's rule (_claim). Returns whether `w` took it into
        what it holds."""
        about, quote = [by["id"]], ""
        if text is not None:
            quote = cut_quote(_quotable(text, SAY_MAX), self._relay()["quote"][0])
            known = self._has_met(w)
            groups = named_people(text, self.state["agents"], by["id"])
            if not any(group - {w["id"], by["id"]} for group in groups):
                groups = self._context_people(w, by, text, before_id=eid) or groups
            for group in groups:
                for i in sorted(group - {w["id"], by["id"]}):  # a shared first name: those of them the hearer knows
                    if i not in about and (len(group) == 1 or i in known) and len(about) < 5:
                        about.append(i)
        return self._hold_claim(w, {"id": eid, "origin": eid, "by": by["id"], "to": w["id"], "k": k, "x": x,
                                    "quote": quote, "about": about, "from": by["id"],
                                    # invariants.py:5355 requires sim.events[c["id"]].tick == c["tick"]; differs from
                                    # state["tick"] when _worked_for_told fires at a later food hand-over.
                                    "tick": self.events[eid].tick,
                                    "hops": 0, "what": claim_words(k, x, by["name"], w["name"], 0)})

    def _hold_claim(self, a: dict, c: dict) -> bool:
        """`a` takes claim `c` into what it holds: one claim per origin, the one with fewer hops, then the fresher
        (R9), and at most the stake's `keep`. Past it the lowest kind goes first (relay-2a, S3: claims.RANK), the
        oldest of that kind, but never one held for an open tell. The one just taken is weighed like the rest: where
        it is the lowest kind held, and no older one of its kind is, it is the one that goes, so small news never
        pushes a theft out of a full holder (Review, #131). One newcomer stays as it arrives, whatever else is held
        (Steering 2026-12-03 11:47Z): a claim spoken to `a` directly, or delivered to it for a tell. The answer to a
        line reads that claim, and a tell `a` takes in that answer holds it (_tell_claim); what is carried on
        purpose is not lost on arrival. From the next arrival on it is weighed like the rest, unless a tell holds
        it. A claim that goes takes the record of how its tells ended with it (R12). Returns whether `a` holds `c`
        once this is done."""
        cs = a.setdefault("claims", [])
        old = next((o for o in cs if o["origin"] == c["origin"]), None)
        if old is not None:
            if (old["hops"], -old["tick"]) <= (c["hops"], -c["tick"]):
                return False
            cs.remove(old)
        cs.append(c)
        held = {r["origin"] for r in a.get("relays", [])}
        stays = (c["k"] == "said" and c["hops"] == 0) or bool(c.get("relay"))  # spoken to it, or delivered for a tell
        while len(cs) > self._relay()["keep"]:
            free = [o for o in cs if o["origin"] not in held and not (stays and o is c)]
            if not free:
                break
            cs.remove(min(free, key=lambda o: (-RANK[o["k"]], o["tick"], o["id"])))
        if "relayed" in a:  # R12: how a tell ended is kept as long as its claim is
            kept = {o["origin"] for o in cs}
            a["relayed"] = [d for d in a["relayed"] if d["origin"] in kept]
            if not a["relayed"]:
                del a["relayed"]
        if "comes" in a:  # relay-3: and how a request ended; one still open stays whatever is dropped
            kept = {o["origin"] for o in cs}
            a["comes"] = [d for d in a["comes"] if "end" not in d or d["origin"] in kept]
            if not a["comes"]:
                del a["comes"]
        return any(o is c for o in cs)

    def _note_pass_teller(self, y: dict, x: dict, c: dict):
        """Record in the teller's own notes that they passed claim `c` to `x`, matching sim_voice's contract
        that a pass leaves a note with both sides so a villager remembers gossip they just spread."""
        self._note(y["id"], f"told {x['name']} ({x['role']}): {claim_said(c)}")

    def _pass(self, y: dict, x: dict, c: dict, eid: int, relay: bool = False) -> bool:
        """`y` tells `x` its claim `c`, in event `eid` (a talk, or a tell's `told`): `x` holds it one hop on, its
        quote cut for that hop and, two hops out, the one it was first said to no longer named (R3). A claim
        delivered for a tell (`relay`) keeps its quote whole: it is carried on purpose. The one place a claim is
        taken up from another villager: returns whether `x` now holds it (False: it held one as good already)."""
        agents, q = self.state["agents"], self._relay()["quote"]
        h = c["hops"] + 1
        hearsay = h >= len(q) and not relay  # relay-4: past the last quoted hop (a world without it passes none)
        quote = c["quote"] if relay else cut_quote(c["quote"], q[min(h, len(q) - 1)])
        new = {"id": eid, "origin": c["origin"], "by": c["by"], "to": c["to"], "k": c["k"], "x": c["x"],
               "quote": quote if not hearsay or c["k"] == "said" else "",
               "about": list(c["about"]), "from": y["id"], "tick": self.state["tick"], "hops": h,
               "what": claim_words(c["k"], c["x"], agents[c["by"]]["name"], agents[c["to"]]["name"],
                                   0 if c["to"] == x["id"] and c["k"] in BROKEN else h),  # record-lines (b): "me"
               **({"relay": 1} if relay else {}), **({"hearsay": 1} if hearsay else {})}
        asked = f", as {agents[c['by']]['name']} asked" if relay else ""
        about = "" if c["by"] in self._met_in_person(x) else f" about {agents[c['by']]['name']}, whom I've never met"
        self._note(x["id"], f"heard people say{about}: {claim_said(new)}" if hearsay
                   else f"{y['name']} told me{about}{asked}: {claim_said(new)}")
        if not hearsay and not relay:
            self._note_pass_teller(y, x, c)
        took = self._hold_claim(x, new)
        if took and c["k"] in ("broke", "late", "broke_come", "late_come"):  # contract-1 (R4 left this to (e)): a
            self._heard_word(x, new, eid)  # broken word heard of counts with the hearer, and so does hearing it was
            # made good; G2's promise to come is a word like any other (Review of #154)
        elif took and c["k"] in ("kept", "kept_come") and self._standing_stake() is not None:
            self._heard_kept(x, new, eid)  # Engine 157 K2: and so does a word kept, under standing
        if not hearsay:  # relay-4: hearsay passes in silence (no teller to voice it, no turn for the listener)
            self._voice_queue(y, x, c, eid)  # relay-2b: the pass is made; saying it aloud comes after, gates nothing
        return took

    def _body_between(self, y: dict, x: dict) -> bool:
        """body-claims-1 (Steering 2026-12-03 13:19Z; relay-1's ruling that the body holds no claims, because the
        player's memory is the player's own): whether a player holds either of the two. While it does, that body
        neither receives a claim nor passes one on, in a talk pair or a `told`. What the villager held stays as it
        was and travels again on release; a tell's clock runs on (_lapse). What the body itself says or does to a
        villager is still that villager's first-hand claim (_claim): that is the player's act, not a pass."""
        return self._possessed(y) or self._possessed(x)

    def _gossip(self, y: dict, x: dict, tick: int) -> dict | None:
        """relay-1 (R3): the one claim `y` may pass to `x` in a talk: about a third party, not on its last hop, and
        not one `x` holds as well or better already; the one `y` holds for a tell first, then (relay-2a, S2) by
        kind (claims.RANK: a theft, a refusal, a gift or words, a trade), then its most recent. Never a broken word
        `y` holds was made good (contract-1, Contracts._made_good): ranked with a theft, it would go out ahead of its
        own repair from everyone who knows of both. A
        claim about the player's body may reach anyone, met or not, so word of it can get somewhere before it does
        (Steering 2026-12-03 04:35Z); one about anyone else only someone who has met them. `x`'s credulity decides
        whether it takes it up, on a keyed draw, as for a thief. Nothing passes to or from a body a player holds
        (_body_between)."""
        if self._body_between(y, x):
            return None
        last, known = self._last_hop(), self._has_met(x) | {self.state.get("player", {}).get("agent")}
        unmet = set(self._relay().get("hearsay", {}).get("unmet", ()))  # relay-4: a wrong travels past acquaintance
        mine = {o["origin"]: o["hops"] for o in x.get("claims", [])}
        held = {r["origin"] for r in y.get("relays", [])}
        stale = self._made_good(y)  # contract-1: a broken word `y` holds was made good; "paid late" is the news of it
        cands = [c for c in y.get("claims", [])
                 if c["hops"] < last and c["by"] not in (x["id"], y["id"]) and c["to"] != x["id"]
                 and (c["by"] in known or c["k"] in unmet) and mine.get(c["origin"], last + 1) > c["hops"] + 1
                 and c["origin"] not in stale]
        if not cands:
            return None
        c = max(cands, key=lambda c: (c["origin"] in held, -RANK[c["k"]], c["tick"], c["id"]))
        roll = self.rng.at(f"cred:{x['id']}:{y['id']}:claim:{self._claim_key(c)}", tick, 0, 999)
        return c if roll < x["cognition"]["credulity"] else None

    def _claim_key(self, c: dict) -> str:
        """What names a claim in its take-up draw's key (Steering 2026-12-03 10:19Z): its own first facts, and never
        an event's number. The tick it began in, who did it to whom and its kind, then its place among the events
        of that tick that are like its first one (the same kind of event by the same actor; 0 for the first), so
        two claims never share a draw. An event's number moves whenever an event of any new kind is logged before
        it, and a stake that only adds events would then pass other claims than the world without it. Only the
        origin's own facts are cached (its tick and that place, which the log behind it fixes); who did it to whom and
        its kind are each claim's own. One event can be the origin of several first-hand claims, each with its own
        `to` (Engine 157's give_chest: one for each villager who saw it), and a key cached whole by origin would give
        every one of them the `to` of whichever was asked first, which a resumed run (an empty cache) asks in another
        order: its draws, and so its bytes, would differ (E2B review B3)."""
        keys = self.__dict__.setdefault("_claim_keys", {})  # by origin: the log behind an event never changes
        if c["origin"] not in keys:
            first = self.events[c["origin"]]
            n, i = 0, c["origin"] - 1
            while i >= 0 and self.events[i].tick == first.tick:
                n += self.events[i].kind == first.kind and self.events[i].actor == first.actor
                i -= 1
            keys[c["origin"]] = (first.tick, n)
        t, n = keys[c["origin"]]
        return f"{t}.{c['by']}.{c['to']}.{c['k']}.{n}"

    def _tell_no(self, a: dict, whom, c: dict | None, shown=(), named: bool = False) -> str | None:
        """relay-1 (R5, R10): why `a` can't take on telling `whom` its claim `c`, or None. The target exists, isn't
        `a`, the one the claim is about or a player's body, and is someone `a` has met or stands with (or stood with
        as it was asked: `shown`, those its prompt offered, one of whom may have set off since), or (relay-1b, F-d)
        a stranger the claim itself names; it holds at most the stake's `open` tells open for one player (F-e). And
        it isn't telling them already: a tell to someone it holds an open tell to, for the same body, is the same
        promise said again ("Not yet, I will"), so nothing new is taken on. Only a call that names its claim
        (`named`: the verb's, R6) may add a second message for them, and then only a claim it isn't already
        carrying to them."""
        agents = self.state["agents"]
        if c is None:
            return "no claim"
        if c.get("hearsay"):  # relay-4: what people say has no one to answer for it, and carries no message
            return "hearsay"
        if not (_is_int(whom) and 0 <= whom < len(agents)) or whom in (a["id"], c["by"]) or self._possessed(agents[whom]):
            return "unknown target"
        if any(r["to"] == whom and r["for"] == c["by"] and (not named or r["origin"] == c["origin"])
               for r in a.get("relays", [])):
            return "already telling"
        if not named and whom in self._passing(a, agents[c["by"]]):
            return "already passed"
        if (whom not in self._has_met(a) and whom not in shown and whom not in c["about"]
                and not self._together(a, agents[whom])):
            return "not met"
        if len(self._tells_for(a, c["by"])) >= self._relay()["open"]:
            return "too many tells"
        if self._tw_relays_unheld(c):  # Engine 154: a line that held nothing is never relayed, by answer or verb
            from .sim_twoway import TW_RELAY_NO
            return TW_RELAY_NO
        return None

    def _tell_claim(self, a: dict, line: dict | None, whom) -> dict | None:
        """relay-1: what a tell holds when `a`, answering a body's line to it (the claim `line`), names `whom`: that
        body's latest line in this conversation that names `whom`, and with no such line the one being answered. So
        "tell B I said hi", then "will you?", passes on the first line and not the question (Steering 2026-12-03
        05:30Z). The conversation: the body's lines to `a`, each said while the talk window of the one before was
        still open (OCCASION_TICKS), as far back as `a` still holds them. A line names those its claim is about."""
        if line is None:
            return None
        return next((c for c in self._conversation(a, line) if whom in c["about"][1:]), line)

    def _conversation(self, a: dict, line: dict) -> list[dict]:
        """The conversation the claim `line` closes, newest first: the body's lines to `a`, each said while the talk
        window of the one before was still open (OCCASION_TICKS), as far back as `a` still holds them (_tell_claim)."""
        said = sorted((c for c in a["claims"] if c["k"] == "said" and c["hops"] == 0 and c["by"] == line["by"]
                       and (c["tick"], c["id"]) < (line["tick"], line["id"])), key=lambda c: (-c["tick"], -c["id"]))
        talk = [line]
        for c in said:
            if c["tick"] + OCCASION_TICKS <= talk[-1]["tick"]:
                break
            talk.append(c)
        return talk

    def _talk_named(self, a: dict, said) -> list[int]:
        """relay-3b (B; Steering 2026-12-04 07:19Z): those the earlier lines of this conversation named, for an
        answer to the line `said` (its event) that names no one: "Tell B to come find me", then "Will you?" may name
        B and nobody else. In the relay-3 AI playtest, 3 of 18 tells went to someone the player never named."""
        line = next((c for c in a.get("claims", []) if c["origin"] == said), None)
        if line is None:
            return []
        out = []
        for c in self._conversation(a, line)[1:]:
            for i in c["about"][1:]:
                if i not in out:
                    out.append(i)
        return out

    def _tell_lines(self, a: dict, said, ids) -> dict[int, int]:
        """relay-3: for each of `ids` an answer to the line `said` (its event) may name, the line a tell to them
        would hold where that isn't the line being answered (_tell_claim): {whom: that line's `said` event}. What a
        message asks of its hearer is read from the line the message carries, never from the question after it
        (Review of #138 at c20b5d2; Steering 2026-12-04 04:33Z)."""
        line = next((c for c in a.get("claims", []) if c["origin"] == said), None)
        held = {i: self._tell_claim(a, line, i) for i in ids}
        return {i: c["origin"] for i, c in held.items() if c is not None and c["origin"] != said}

    def _passing(self, a: dict, sp: dict) -> list[int]:
        """relay-1b (F-b, widened after the words read B4-2; Steering 2026-12-03 08:16Z): those between whom and `a`
        speaker `sp`'s message already passes, in either direction, by what the world holds: someone `a` is still
        to tell for `sp`; someone whose message's state reads "told" (_tell_ends, so for as long as `a` holds that
        claim); the one who brought `a` a message of `sp`'s (a claim delivered for a tell); and anyone who holds an
        open tell from `sp` to `a`. An answer's `tell` offers none of them, and a reply that names one takes
        nothing on: B4-2's field named them 42 times with no promise in the words. The cost is F-b's: a new
        message for one of them can't be taken while the old one stands."""
        out = [r["to"] for r in self._tells_for(a, sp["id"])]
        out += [who for who, end in self._tell_ends(a, sp).items() if end == "told"]
        out += [c["from"] for c in a.get("claims", []) if c["by"] == sp["id"] and c.get("relay")]
        out += [o["id"] for o in self.state["agents"]
                if any(r["to"] == a["id"] and r["for"] == sp["id"] for r in o.get("relays", []))]
        return list(dict.fromkeys(out))

    def _tells_for(self, a: dict, by: int) -> list[dict]:
        """relay-1 (R10, R11): the tells `a` holds open for what body `by` said or did, in the order it took them."""
        return [r for r in a.get("relays", []) if r["for"] == by]

    def _errand_day(self, a: dict, by: int) -> int:
        """relay-1b (F-e): the errand day of a tell `a` takes now for body `by`: the first day, from today, with
        fewer than the stake's `a_day` of its tells for that body on it. The one number that is both the day's
        limit and the queue: a tell past today's room waits for tomorrow's, and so on."""
        day, book = self.state["tick"] // TICKS_PER_DAY, a.get("tell_day", {}).get(str(by), {})
        while book.get(str(day), 0) >= self._relay()["a_day"]:
            day += 1
        return day

    def _tell_ends(self, a: dict, sp: dict) -> dict:
        """relay-1 (R12): how the tells `a` took for speaker `sp` ended, one end a person, in the order they ended:
        {whom: "told" or "lapsed"}, for as long as it holds the claim each was about. Someone it still holds an
        open tell to is not here (R11 speaks for them); otherwise the tell to them that ended last speaks."""
        still = {r["to"] for r in self._tells_for(a, sp["id"])}
        last = {}
        for d in a.get("relayed", []):  # in the order they ended
            if d["for"] == sp["id"] and d["to"] not in still:
                last.pop(d["to"], None)
                last[d["to"]] = d["end"]
        return last

    def _open_tells(self, a: dict, sp: dict) -> str:
        """relay-1 (R11): the fact, for an answer's tail, of the tells `a` still holds for speaker `sp`: who it has
        not yet told. Empty when it holds none."""
        agents, names = self.state["agents"], []
        for r in self._tells_for(a, sp["id"]):
            if agents[r["to"]]["name"] not in names:
                names.append(agents[r["to"]]["name"])
        return f" You have not yet told {listed(names)} what {sp['name']} asked you to pass on." if names else ""

    def _ended_tells(self, a: dict, sp: dict) -> str:
        """relay-1 (R12): the fact, for an answer's tail, of how the tells `a` took for speaker `sp` ended
        (_tell_ends): whom it told, and whom it never got to tell. Its own note of an ending is the last of its day
        and seldom stays in "# Earlier"; this is the world's record, so "did you tell them?" has a true answer on
        any later day."""
        agents, last, out = self.state["agents"], self._tell_ends(a, sp), ""
        for end, words in TELL_ENDED.items():
            names = [agents[i]["name"] for i, e in last.items() if e == end]
            if names:
                out += words.format(who=listed(names), asker=sp["name"])
        return out

    def _tell_states(self, a: dict, sp: dict) -> list[list[str]]:
        """relay-1b (F-a): the answer's first fields, one per person the tail's R11 and R12 facts name for speaker
        `sp`: [the field's name, its one value], the true state of the message for them. Those it has not yet told
        first, in the order it took them on, then the ended, latest first; at most the stake's `open`. One field a
        person, as the facts are one a person, so no two names collide. The mind writes the state before its words,
        and the schema leaves it only the true one."""
        agents, out = self.state["agents"], {}
        for r in self._tells_for(a, sp["id"]):
            out.setdefault(r["to"], TELL_STATES["open"])
        for who, end in reversed(self._tell_ends(a, sp).items()):
            out[who] = TELL_STATES[end]
        return [[tell_key(sp["name"], agents[i]["name"]), state] for i, state in out.items()][:self._relay()["open"]]

    def _end_tell(self, a: dict, r: dict, end: str):
        """relay-1 (R12): the tell `r` that `a` held has ended (`told` or `lapsed`): it stays on its holder as
        {to, for, origin, end}, one per claim and person, until that claim is dropped (_hold_claim)."""
        done = [d for d in a.get("relayed", []) if (d["to"], d["origin"]) != (r["to"], r["origin"])]
        a["relayed"] = done + [{"to": r["to"], "for": r["for"], "origin": r["origin"], "end": end}]

    def _tell(self, a: dict, whom: int, c: dict, parents, ask: str | None = None) -> int:
        """relay-1 (R5): `a` takes it on itself to tell `whom` its claim `c` (checked: _tell_no). The engine holds it
        from here: a `tell` event that names its errand day (_errand_day), an open relay in a's state, and an errand
        in its free time from that day on (_tell_due). relay-3 (R1): `ask`, the request the message carries for
        `whom` as the answer's own field named it, is held on the tell and travels with it."""
        agents, tick = self.state["agents"], self.state["tick"]
        day = self._errand_day(a, c["by"])
        more = {"ask": ask} if ask else {}
        tid = self._emit("tell", "rule", a["id"], {"to": whom, "claim": c["id"], "for": c["by"], "day": day, **more},
                         [*parents, c["id"]])
        a.setdefault("relays", []).append({"to": whom, "origin": c["origin"], "for": c["by"], "event": tid, "tick": tick,
                                           "day": day, **more})
        if "relayed" in a:  # R12: taken on again, its earlier end no longer speaks for this claim and person
            a["relayed"] = [d for d in a["relayed"] if (d["to"], d["origin"]) != (whom, c["origin"])]
            if not a["relayed"]:
                del a["relayed"]
        # F-e: the days' counts of its tells for this body. A day gone by is dropped once no open tell is on it
        on = {r["day"] for r in self._tells_for(a, c["by"])}
        book = {d: n for d, n in a.get("tell_day", {}).get(str(c["by"]), {}).items()
                if int(d) >= tick // TICKS_PER_DAY or int(d) in on}
        a.setdefault("tell_day", {})[str(c["by"])] = {**book, str(day): book.get(str(day), 0) + 1}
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

    def _tell_due(self, a: dict):
        """relay-1 (R5): the errand of a tell `a` holds, as a rule's one-off like a supply run: in its own free time
        only (_errand_free), once a day for each, once its target is up, it goes to where the target is, within
        the stake's step_ticks. relay-1b (F-e): from the tell's errand day on, by errand day and then in the order taken."""
        rl = self._relay()
        if rl is None or not a.get("relays") or not self._errand_free(a):
            return
        day = self.state["tick"] // TICKS_PER_DAY
        for r in sorted(a["relays"], key=lambda r: (r["day"], r["event"])):
            b = self.state["agents"][r["to"]]
            if r["day"] > day or r.get("tried") == day or b["asleep"] or self._possessed(b):
                continue  # body-claims-1: no errand sets off to a body a player holds; it waits, on the tell's clock
            if (grant := self._agenda_take(a, "tell")) is None:
                return
            eid = self._emit("tell_due", "rule", a["id"], {"to": b["id"], "for": r["for"]}, [r["event"]])
            # as a supply run: a running intent is paused, not dropped, and resumes when the errand ends
            self._agenda_put(a, grant, {"do": "tell", "target": b["id"], "left": rl["step_ticks"], "event": eid, "relay": r["event"]})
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
            self._agenda_clear(y, "told")  # a talk pair delivered it: its errand has nowhere to go
        tid = self._emit("told", "rule", y["id"], {"to": x["id"], "claim": c["id"], "for": r["for"]}, [eid, relay])
        self._pass(y, x, c, tid, relay=True)
        self._note(y["id"], f"told {x['name']} what {self.state['agents'][r['for']]['name']} asked me to pass on")
        self._met(y, x["id"])
        self._met(x, y["id"])
        if r.get("ask") and self._come() is not None:
            drawn = self._come_draw(x, r, tid)
            for q in self.state.get("voice", []):  # R3: where the delivery is said aloud, the hearer's turn states it
                if drawn and q["event"] == tid:
                    q["come"] = drawn
        return tid

    # ------------------------------------------------------------------ relay-3: a heard request becomes an act
    def _come(self) -> dict | None:
        """relay-3: this world's `come` part of the relay stake (claims.COME's parameters), or None: no answer has an
        `asks` field, no tell holds a request, and the log is engine 55's."""
        return (self._relay() or {}).get("come")

    def _come_limit(self, x: dict, asker: dict) -> int:
        """How likely `x` is to go to `asker` when it hears that `asker` asks for it, out of 1000 (R2): the stake's
        base, half its agreeableness and a quarter of how it feels about the asker, as a kin's ask reads them."""
        return _clamp(self._come()["base"] + x["traits"]["agreeableness"] // 2 + self._rel(x, asker["id"])["affinity"] // 4)

    def _come_draw(self, x: dict, r: dict, tid: int) -> str | None:
        """relay-3 (R2): the request tell `r` carried has reached its hearer `x` (the `told` event `tid`). One keyed
        draw on (the line's origin, the hearer) decides whether it comes. A yes is a `come` event and a record in x's
        state, an errand in its free time from here on (_come_due); a no writes nothing. The request is drawn once
        for a line and a hearer: told it again, by a second teller, `x` neither goes twice nor changes its mind,
        for as long as it holds how the first went. A sick hearer isn't drawn (Steering 2026-12-04 00:30Z): the
        sick run no errand, so a yes would be a visit that lapses; told again once it is well, it is drawn as
        usual. relay-3b (C): while a draw about this asker holds (_come_held), any line told answers as it drew and
        nothing new is written; where a yes to this asker is still open (its errand outlived the bedtime that ended
        its draw), a later day's line holds yes again and rolls nothing (Review at #141). Returns "yes" or "no", the answer that now holds, or None where nothing was drawn."""
        agents, tick = self.state["agents"], self.state["tick"]
        asker = agents[r["for"]]
        if str(x["id"]) in self.state.get("sick", {}).get("ill", {}):
            return None
        held = self._come_held(x, asker["id"])
        if held is not None:  # relay-3b (C): asked again the same day, by any line, it answers as it drew
            return held
        if any(c["to"] == asker["id"] and "end" not in c for c in x.get("comes", [])):  # Review at #141: a yes
            # whose errand outlived the bedtime that ended its draw still stands; asked again, it answers yes anew
            x.setdefault("drawn", []).append({"to": asker["id"], "drawn": "yes", "event": tid})
            return "yes"
        if any(c["origin"] == r["origin"] for c in x.get("comes", [])):
            return None
        stream = f"come:{r['origin']}:{x['id']}"
        roll, limit = self.rng.at(stream, 0, 0, 999), self._come_limit(x, asker)
        if roll >= limit:
            x.setdefault("drawn", []).append({"to": asker["id"], "drawn": "no", "event": tid})
            return "no"
        eid = self._emit("come", "rule", x["id"], {"to": asker["id"], "stream": stream, "roll": roll, "limit": limit}, [tid])
        x.setdefault("comes", []).append({"to": asker["id"], "origin": r["origin"], "event": eid, "tick": tick,
                                          "via": self.events[tid].actor})  # relay-3b (D): who told it, for the `came`
        x.setdefault("drawn", []).append({"to": asker["id"], "drawn": "yes", "event": tid})
        self._note(x["id"], f"mean to go and find {asker['name']}, who asked for me")
        return "yes"

    def _come_facts(self, f: Between, a: dict, sp: dict) -> str:
        """relay-3b (A): the answer's tail to `sp`, who asked for `a` to come: the draw while it holds, in the hearer's
        turn's own sentence (sim_voice.HEARD_COME)."""
        from .sim_voice import HEARD_COME
        # G2 (Steering 2026-12-05 15:14Z, L50): only a drawn request says "{asker} asks you": a promise to come the
        # villager made itself (an open `come` clause) opens the answer with H3's field alone (_come_held)
        d = drawn_for(f, a["id"], sp["id"]) if self._come() is not None else None
        return "" if d is None else HEARD_COME[d.drawn].format(asker=sp["name"])

    def _come_held(self, x: dict, asker: int) -> str | None:
        """relay-3b (A, C; Steering 2026-12-04 07:19Z): what `x` drew about `asker`'s request to come, while the draw
        holds: from the `told` it was drawn at until x's next bedtime, whatever line carried it. A yes holds while
        x hasn't come yet. "yes", "no", or None: nothing drawn, or nothing that still holds."""
        d = next((d for d in x.get("drawn", []) if d["to"] == asker), None)
        if d is None:  # G2: a promise to come it made itself, said and held, holds yes until it is kept or broken
            return "yes" if self._vows() and self._vow_open(x, asker) else None
        return d["drawn"]

    def _come_due(self, a: dict):
        """relay-3 (R2): the errand of a request `a` said yes to, as a tell's (_tell_due): in its own free time only,
        once a day, once the asker is up, it goes to where the asker is now, within the stake's step_ticks. The walk
        is the reach step `seek`, which follows a target that moves. The asker's body may be one a player holds: the
        request was theirs (R5)."""
        rl = self._relay()
        if rl is None or not a.get("comes") or not self._errand_free(a):
            return
        day = self.state["tick"] // TICKS_PER_DAY
        for c in sorted((c for c in a["comes"] if "end" not in c), key=lambda c: c["event"]):
            b = self.state["agents"][c["to"]]
            if c.get("tried") == day or b["asleep"]:
                continue
            if self._bed_near(b):
                continue  # relay-3b (E): in the asker's last waking hour the errand waits for the morning
            if (grant := self._agenda_take(a, "come")) is None:
                return
            eid = self._emit("come_due", "rule", a["id"], {"to": b["id"], "near": int(self._near(a, b))}, [c["event"]])
            self._agenda_put(a, grant, {"do": "seek", "target": b["id"], "left": rl["step_ticks"], "event": eid, "come": c["event"]})
            return

    def _come_waits(self, a: dict, holder: dict) -> bool:
        """Whether a `seek` that has reached the one who asked ends in nothing yet (R5; Review at #138): the errand
        of a request, in a body a player took while it was under way and has ordered within the hour. A held body
        walks no request, so it neither meets nor has come by rule; once the player has been still for the hour the
        body's own day goes on, as a delivery's does (Contracts._errand_waits). The errand's time runs meanwhile."""
        return (holder.get("come") is not None or holder.get("vow") is not None or holder.get("mend") is not None) \
            and self._possessed(a) and not self._idle(a)  # G2: a walk to keep or make good a promise to come too

    def _came(self, a: dict, b: dict, come: int, due: int):
        """relay-3 (R2, R5): `a` stands with `b`, who asked for it: a `came` event, and the request is done. Beside a
        body a player holds it stays for LISTEN_TICKS, as one spoken to does, so the player can speak."""
        c = next((c for c in a.get("comes", []) if c["event"] == come and "end" not in c), None)
        if c is None:
            return
        self._come_end(a, c, "came")
        # relay-3b (D): through whom it was asked for, for the player's feed (the words read of 2026-12-04 08:08Z
        # dropped the comer's own sentence, results/raw/relay-3/words4/read-4.md)
        eid = self._emit("came", "rule", a["id"], {"to": b["id"], "via": c["via"]}, [due, come])
        self._note(a["id"], f"went and found {b['name']}, as they asked")
        a["drawn"] = [d for d in a.get("drawn", []) if d["to"] != b["id"]]  # relay-3b: the yes is kept
        if not a["drawn"]:
            del a["drawn"]
        if self._possessed(b) and (grant := self._agenda_take(a, "beside")) is not None:
            self._agenda_put(a, grant, {"do": "stay", "target": None, "place": self._dest(a), "event": eid, "left": LISTEN_TICKS,
                                        "talk": True})

    def _come_end(self, a: dict, c: dict, end: str):
        """How request `c` ended stays on `a` while it holds the line's claim, so the same line told again draws
        nothing new (as a tell's end, R12); with the claim gone already, the record goes with it."""
        c.pop("tried", None)
        if any(o["origin"] == c["origin"] for o in a.get("claims", [])):
            c["end"] = end
        else:
            a["comes"].remove(c)
            if not a["comes"]:
                del a["comes"]

    def _come_lapse(self, a: dict):
        """relay-3 (R2): at its bedtime a day or more after it said yes, `a` hasn't come: a `come_lapsed` event and a
        note for the reflection it is about to write. How a request ended is kept while its claim is (_hold_claim)."""
        tick, agents = self.state["tick"], self.state["agents"]
        a.pop("drawn", None)  # relay-3b (C): a draw holds until the hearer's next bedtime
        for c in [c for c in a.get("comes", []) if "end" not in c and tick - c["tick"] >= TICKS_PER_DAY]:
            self._come_end(a, c, "lapsed")
            if (a["override"] or {}).get("come") == c["event"]:
                self._agenda_clear(a, "come lapse")
            self._emit("come_lapsed", "rule", a["id"], {"to": c["to"]}, [c["event"]])
            self._note(a["id"], f"never went to find {agents[c['to']]['name']}, who asked for me")

    def _lapse(self, a: dict):
        """relay-1 (R5): at its bedtime the day after a tell's errand day, a day or more after it took it on, `a`
        hasn't delivered it: a `lapsed` event and a note for the reflection it is about to write. A tell that waited
        for a later day (F-e) has its day and the next, as one taken today has. What a broken promise costs is a
        later bet's."""
        tick, agents = self.state["tick"], self.state["agents"]
        for r in [r for r in a.get("relays", []) if tick - max(r["tick"], r["day"] * TICKS_PER_DAY) >= TICKS_PER_DAY]:
            a["relays"].remove(r)
            self._end_tell(a, r, "lapsed")
            if (a["override"] or {}).get("relay") == r["event"]:
                self._agenda_clear(a, "lapse")  # its errand set off just before this bedtime: it has nowhere to go (as a come's)
            self._emit("lapsed", "rule", a["id"], {"to": r["to"], "for": r["for"]}, [r["event"]])
            self._note(a["id"], f"never got to tell {agents[r['to']]['name']} what {agents[r['for']]['name']} asked "
                                "me to pass on")
        if "relays" in a and not a["relays"]:
            del a["relays"]

    def _ask_claim(self, a: dict, t: dict, action: str, eid: int, yes: bool, origin: str, price=None, n: int = 1):
        """relay-1 (R2): an ask for food and its answer, as a claim. A player's own ask is one the villager it asked
        holds; a villager's ask that the player itself answered (agree or decline: origin "rule") is one that
        villager holds. A roll on a held body's own nature is no act of the player's."""
        buy = action == "buy_from"
        if self._possessed(a):
            kind = "asked_yes_n" if not buy and yes and n > 1 else ("bought_" if buy else "asked_") + ("yes" if yes else "no")
            x = str(price) if buy else str(n) if not buy and yes and n > 1 else ""
            self._claim(t, a, kind, eid, x)
        elif self._possessed(t) and origin == "rule":
            self._claim(a, t, ("buy_" if buy else "ask_") + ("met" if yes else "refused"), eid)
        elif not self._possessed(t) and (not yes or not buy):
            # relay-2a (S1; Steering 2026-12-03 08:00Z): between two villagers the asker holds what the other did
            # to it: gave what was asked, or said no. A sale that went through is no news and makes no claim
            self._claim(a, t, ("buy_" if buy else "ask_") + ("met" if yes else "refused"), eid)

    def _none_claim(self, a: dict, t: dict, action: str, eid: int):
        """relay-2a (S1): villager `a` asked villager `t` for food, or to buy it, and `t` had nothing to spare: the
        engine's own no, on a receipt that names `t`. The asker holds it, and the sentence keeps which no it was."""
        if not self._possessed(a) and not self._possessed(t):
            self._claim(a, t, "buy_none" if action == "buy_from" else "ask_none", eid)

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
