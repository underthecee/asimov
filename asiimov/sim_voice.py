"""relay-2b (plan/relay-2b-notes.md; Steering 2026-12-03 08:44Z, and 11:26Z after the words read): a claim that
passes is said aloud, and its listener answers.

A part of Sim (asiimov/sim.py), behind stakes["relay"]["voice"] (claims.VOICE). The claim still passes by rule, in
the tick of its talk or its `told` (Claims._pass): the words come after and gate nothing, so what reaches whom is
relay-2a's whatever a mind says, and a pass whose words never come is relay-2a's silent pass.

  the line   `_pass` queues the pass (state["voice"]). The next commit files one request for the teller, kind `pass`,
             beside its own request of the tick and never in its place. Its tail states the claim as the engine holds
             it; the reply is {says}. Landed, it is a `voiced` event: the teller's words, said to the listener.
  the answer a landed line queues the listener's one turn, kind `heard`: the line quoted whole, the claim as the
             listener now holds it, and words back, a second `voiced`. Words only: the engine holds no act for this
             turn (the words read of 2026-12-03 found a free act beside free words to be two separate choices), so
             what a listener does about news comes through its ordinary plans, which show the claim. The teller gets
             no turn back: 2 calls a voiced pass.
  silent     a pass or a turn that is not asked is an `unvoiced` event with its reason: the one asked asleep, sick,
             with a call out, or with a request of its own this tick; either of the two a player's body; the teller
             past its day's share (the last line of which is kept for a theft or a refusal: _voice_room); the
             listener asleep by then; or a reply with no words. A player's body neither says a mind's line nor is
             said one: where a player takes either of the two while the call is out, the reply lands as `unvoiced`
             too ("body"), and no turn follows.

A voice call is out like a plan under pace-2 (state["voicing"], one a villager at a time): where pace-2 holds it
lands two ticks on, elsewhere in the commit that filed it. Its words reach no memory: the pass already left its
note with both, in the engine's words, and a line that drifts from the claim moves nobody further than the claim.
"""
import json
from dataclasses import asdict

from . import calls, claims as claim_rules
from .claims import HEARD_ATTEMPT, PASS_ATTEMPT, PLEA_ATTEMPT, PLEA_BACK_ATTEMPT, RANK, yours as claim_yours
from .events import canonical
from .memory import PASS_LINE, PLEA_LINE, assemble_prompt, heard_line, plea_back_line, prompt_hash, recall_slot
from .contracts import PLEA_STATE
from .minds import MindRequest, due_reply
from .sim_base import SAY_MAX, TICKS_PER_DAY, _quotable
from .sim_talk import ID_REF, clip_reply

# The teller's ask. The wording is the words read's to pass (plan/relay-2b-notes.md, the bars).
PASS_ASK = (" says is what you say to {who} now, aloud, in one line: tell them this in your own words, and add nothing"
            " that is not written here. Never copy raw quotation marks or cut-off text ending in '…' verbatim;"
            " put only what is written here into your own words without guessing any cut-off part.")
# The listener's ask: words back, and nothing else (Steering 2026-12-03 11:26Z).
HEARD_ASK = " You answer them now. says is what you say back to {who}, aloud, in one line."
# claims.HEARD_STATES_NOTHING: the turn's true state, stated with the facts before the ask; the reply's first field says it again
HEARD_NOTHING = " You do nothing more about it now."
# Engine 156 (F6; plan 05 §2.4: told a claim a second time, Rika answered "Anbalu mentioned that to me as well", a
# first-hand source the log never held): where the listener had heard what it is told before, its heard turn says
# from whom and when, beside what it now knows: from the claim it holds where that isn't this telling's (heard_again),
# else from the first line said aloud to it about the claim before this one (heard_before). A claim told again with
# fewer hops, or fresher, takes the place of the one held (R9), so the log is what still knows. A seam: False for 155.
HEARD_AGAIN = True
# Engine 158 (§3.4; the Wave E check-1 audit §6.3, 119 heard turns): where neither of those finds it, from the earliest
# talk or `told` before the line that passed the claim to it from a teller its own note names ("X told me": a hop on,
# not hearsay), other than this telling (heard_earlier). A prompt seam: False for 157.
HEARD_EARLIER = True


def heard_when(tick: int, now: int) -> str:
    """When `tick` was, said at `now`: "at 17:30" today, else the day as the clock names it ("yesterday", "on
    Monday")."""
    d, m = now // TICKS_PER_DAY - tick // TICKS_PER_DAY, (tick % TICKS_PER_DAY) * 10
    return f"at {m // 60:02d}:{m % 60:02d}" if d == 0 else "yesterday" if d == 1 \
        else f"on {claim_rules.day_name(tick, TICKS_PER_DAY)}"


def heard_again(c: dict, telling: int, teller: str, now: int) -> str:
    """Engine 156 (F6): " You heard this already, from Isba Deis at 17:30." where the claim `c` the listener holds is
    not the one this telling (the talk or `told` it was passed in, event `telling`) gave it, and came to it from
    someone (a hop on); else empty. `teller` names the one it came from (c["from"])."""
    if not HEARD_AGAIN or c["id"] == telling or not c["hops"]:
        return ""
    return f" You heard this already, from {teller} {heard_when(c['tick'], now)}."


def heard_before(events, listener: int, origin: int, upto: int):
    """Engine 156 (F6): the first line said aloud to `listener` about the claim that began at event `origin` (a pass's
    `voiced`, in reach: not `apart`), before event `upto`; or None."""
    if not HEARD_AGAIN:
        return None
    for i in range(origin + 1, min(upto, len(events))):  # nothing before its first cause speaks of it
        e = events[i]
        if e.kind == "voiced" and e.data.get("turn") == "pass" and e.data.get("to") == listener \
                and e.data.get("claim") == origin and not e.data.get("apart"):
            return e
    return None


def told_claim(events, holder: int, cid) -> tuple:
    """Engine 158 (§3.4): (origin, hops) of the claim event `cid` gave `holder`, from the log alone, as Claims._pass
    counts them. A claim's id is the event that gave it: a talk that passed it to `holder` (its `claims`, [[to, the
    teller's claim id]], the teller the other of the two) or a `told` to it leads back to the teller's own, one hop
    each, and any other event began a claim first-hand (hops 0). (None, None) where `cid` gave `holder` none."""
    hops = 0
    while type(cid) is int and 0 <= cid < len(events):
        e = events[cid]
        if e.kind == "talk":
            pair = (e.actor, e.data.get("with"))
            got = next((c for x, c in e.data.get("claims", ()) if x == holder), None) if holder in pair else None
            holder = pair[1] if holder == pair[0] else pair[0]
        elif e.kind == "told":
            got, holder = (e.data.get("claim") if e.data.get("to") == holder else None), e.actor
        else:
            return cid, hops
        if not (type(got) is int and got < cid):  # a teller passes on a claim it held before
            return None, None
        cid, hops = got, hops + 1
    return None, None


def heard_earlier(events, listener: int, origin: int, upto: int, told_in, quoted: int | None = None):
    """Engine 158 (§3.4): (the telling, its teller) for the earliest talk or `told` before event `upto` that passed the
    claim begun at event `origin` to `listener` from a teller its note names, other than `told_in` (this telling's
    own); or None. Every such telling left the listener "X told me" (Claims._pass) whether or not it kept the claim,
    but a talk's pass at `quoted` hops or past (the relay stake's quoted hops, relay-4) is hearsay: "heard people say",
    no teller named, and is passed over. A tell's delivery always names its teller. Where the claim held is this
    telling's (heard_again) and no line said aloud came first (heard_before), this is the one the turn names."""
    if not (HEARD_AGAIN and HEARD_EARLIER):
        return None
    for i in range(origin + 1, min(upto, len(events))):  # nothing before its first cause passes it on
        e = events[i]
        if i == told_in or e.kind not in ("talk", "told"):
            continue
        o, hops = told_claim(events, listener, i)
        if o != origin or (e.kind == "talk" and quoted is not None and hops >= quoted):
            continue
        return e, (e.actor if e.kind == "told" or e.actor != listener else e.data["with"])
    return None


def pass_tail(who: str, claim: str, source: str = "", asker: str = "") -> str:
    """The tail of a pass said aloud: whom the teller speaks to, the claim as the engine holds it for the teller,
    where the teller has it from (`source`: who told it, or first-hand), and why it is said where there is a why: a
    player's body asked for it (`asker`)."""
    how = f", which {source} told you" if source else ", which you know first-hand"
    reason = f" {asker} asked you to pass it on to {who}." if asker else ""
    return f" You are talking with {who}. You tell them this{how}: {claim}.{reason}" + PASS_ASK.format(who=who)


# relay-3 (R3): where the delivery carried a request and the engine drew what the listener does about it, the turn
# states that in HEARD_NOTHING's place. {asker}: the one who asks for it. The wording is the words read's to pass.
HEARD_COME = {"yes": " {asker} asks you to come to them. You will: you go and find {asker} when you next have time of"
                     " your own.",
              "no": " {asker} asks you to come to them. You will not go, now or later."}


# contract-3: a plea said aloud, and the asked one's answer. The asker's turn states its ask as the engine holds it;
# the asked one's turn quotes the line and states the answer the engine drew, first, in its own field (as a come's).
PLEA_ASK = (" says is what you say to {who} now, aloud, in one line: ask them in your own words, and add nothing"
            " that is not written here.")
PLEAS = ("plea", "plea_back")


def plea_said(who: str, rule: str, price: int, due: str) -> str:
    """The asker's ask, as the engine holds it, to `who`: a loan, or food."""
    return (f"you are short of food today, so you ask {who} to lend you 1 food now, and you offer to pay them {price}"
            f" coin {due}" if rule == "lend" else f"you are short of food today, so you ask {who} for 1 food")


def plea_words(rule: str, price: int, due: str) -> str:
    """The plea in the asker's own first person: what a stub says, and the view's `what`."""
    return (f"Could you lend me 1 food now? I'll pay you {price} coin {due}." if rule == "lend"
            else "Could you spare me 1 food?")


def plea_answer(who: str, rule: str, yes: int, price: int, due: str) -> str:
    """The asked one's answer, as the engine drew it: the value of its PLEA_STATE field."""
    if not yes:
        return "no: you give them nothing"
    return (f"yes: you hand {who} 1 food now, and they owe you {price} coin {due}" if rule == "lend"
            else f"yes: you have no food to spare now, but you will bring {who} 1 food {due}")


# plea-lines (Steering 2026-12-08 14:55Z): the engine 80 after-measure missed line 7 (answer p95 3.56 s, bar 3.27 s),
# and a plea and its answer were ~326 voice calls a rerun. Behind `plea_words` 0, each is said in fixed words, as the
# settled lines are (contracts.OWE_LINES): the ask and its terms, then the drawn answer and its terms, with no mind
# call. The voiced form (plea_tail, plea_back_tail) stays behind `plea_words` 1 for a model that earns it (gate A13).
def plea_says(who: str, rule: str, price: int, due: str) -> str:
    """The asker's line, in the engine's words: its ask and the terms the `plea` event holds."""
    return (f"I'm short of food today, {who}. Could you lend me 1 food now? I'll pay you {price} coin {due}."
            if rule == "lend" else f"I'm short of food today, {who}. Could you spare me 1 food?")


def plea_back_says(who: str, rule: str, yes: int, price: int, due: str) -> str:
    """The asked one's line, in the engine's words: the answer its nature drew, and the terms a yes opened."""
    if not yes:
        return f"No, {who}. I won't give you any food."
    return (f"Yes, {who}. Here's 1 food now. You owe me {price} coin {due}." if rule == "lend"
            else f"I've no food to spare now, {who}, but I'll bring you 1 food {due}.")


def plea_tail(who: str, ask: str) -> str:
    return f" You are talking with {who}. Your ask: {ask}." + PLEA_ASK.format(who=who)


def plea_back_tail(who: str, line: str, answer: str) -> str:
    return (f' {who} just said to you: "{line}" They ask you for food. Your answer, as it stands: {answer}.'
            + HEARD_ASK.format(who=who))


def heard_tail(who: str, line: str, claim: str, fact: str, come: str = "") -> str:
    """The tail of a listener's turn: the teller's line whole, the engine's own sentence beside it (so a line that
    drifts from the claim moves the listener no further than the claim does), one fact about the one it is about,
    and the ask for its words. With claims.HEARD_STATES_NOTHING the turn's true state stands with the facts, before
    the ask: nothing more is done about it now (Steering 2026-12-03 12:07Z, as contract-1's F4 placed it).
    relay-3 (R3): `come`, the drawn state's sentence where the delivery carried a request, in that place."""
    return (f' {who} just said to you: "{line}" What you now know of it: {claim}.{fact}'
            + (come or (HEARD_NOTHING if claim_rules.HEARD_STATES_NOTHING else "")) + HEARD_ASK.format(who=who))


class Voice:
    # ------------------------------------------------------------------ relay-2b: a pass said aloud, and the listener's turn
    def _voice(self) -> dict | None:
        """relay-2b: this world's voice stake (claims.VOICE's parameters, under the relay stake), or None: every
        pass is silent, no `pass` or `heard` call is made, and the log is relay-2a's."""
        return (self._relay() or {}).get("voice")

    def _voice_queue(self, y: dict, x: dict, c: dict, eid: int):
        """`y` has just told `x` its claim `c` in event `eid` (Claims._pass): the pass waits to be said aloud. Filed
        at the next commit (_voice_fly): this tick's for a `told` on an errand, the next tick's for a talk."""
        if self._voice() is not None:
            self.state.setdefault("voice", []).append({"k": "pass", "by": y["id"], "to": x["id"], "origin": c["origin"],
                                                       "event": eid})

    def _voice_no(self, a: dict, q: dict) -> str | None:
        """Why the queued pass or turn `q` of villager `a` is not asked, or None. Neither of the two may be a player's
        body: a body says no mind's line, and no mind's line is said to it (Review, #132). A pass also needs the
        teller within its day's share for the claim's kind (_voice_room) and the listener still awake ("gone": it
        sleeps). Neither needs the two still together: the pass was made in their talk, and the words only say it.
        A villager has one voice call out at a time, and none beside a call or a request of its own."""
        st, key, o = self.state, str(a["id"]), self.state["agents"][q["to"]]
        if a["asleep"]:
            return "asleep"
        if self._possessed(a) or self._possessed(o):
            return "body"
        if key in st.get("sick", {}).get("ill", {}):
            return "sick"
        if q["k"] == "plea" and o["asleep"]:  # contract-3: a plea needs no claim; its listener still awake
            return "gone"
        if q["k"] not in PLEAS and not any(c["origin"] == q["origin"] for c in a.get("claims", [])):
            return "no claim"
        if q["k"] == "pass":
            said, c = a.get("voiced", {}), next(c for c in a["claims"] if c["origin"] == q["origin"])
            if (said["n"] if said.get("day") == st["tick"] // TICKS_PER_DAY else 0) >= self._voice_room(c):
                return "share"
            if o["asleep"]:
                return "gone"
        if key in st.get("inflight", {}) or key in st.get("voicing", {}):
            return "in flight"
        if a["id"] in self.pending or a["id"] in self.decides or a["id"] in self.acts_decides:
            return "busy"
        return None

    def _voice_room(self, c: dict) -> int:
        """How many lines of its day's share a teller may use on claim `c` (the kind order, Steering 2026-12-03
        11:03Z): all `a_day` of them on a theft or a refusal (claims.RANK 0 and 1), and all but the last on anything
        else, a gift, a met ask or a line someone said. So the day's last line is kept for a theft or a refusal,
        and small news never takes it."""
        n = self._voice()["a_day"]
        return n if RANK[c["k"]] <= 1 else max(n - 1, 0)

    def _voice_fly(self) -> dict:
        """File the passes and turns that wait (state["voice"], in the order queued), each asked at once, and take
        back the replies due now as {villager: (its flight record, the request, the reply)}, unapplied: _commit
        applies them in _order, after every other reply of the tick. One not asked is an `unvoiced` event with its
        reason. A call a restart lost is asked again here; replay serves it from the record."""
        st, tick = self.state, self.state["tick"]
        self._vlines = []
        if self._voice() is None:
            return {}
        lines = self._plea_lines()
        for q in st.pop("voice", []):
            a = st["agents"][q["by"]]
            no = self._voice_no(a, q)
            if lines and q["k"] in PLEAS and no in ("in flight", "busy"):
                no = None  # plea-lines: a line in fixed words waits on no call of its own
            if no is not None:
                self._emit("unvoiced", "rule", a["id"], {"to": q["to"], "turn": q["k"], "why": no}, [q["event"]])
                continue
            if lines and q["k"] in PLEAS:  # said in the engine's words, after the tick's replies (_commit)
                self._vlines.append(q)
                continue
            req, prompt_tokens = self._voice_request(a, q)
            if q["k"] == "pass":  # its day's share is counted as it is asked, like its own calls
                day = tick // TICKS_PER_DAY
                a["voiced"] = {"day": day, "n": (a["voiced"]["n"] if a.get("voiced", {}).get("day") == day else 0) + 1}
            fields = calls.frozen(asdict(req), "voicing")
            st.setdefault("voicing", {})[str(a["id"])] = {"req": canonical(fields), "prompt_tokens": prompt_tokens,
                                                          "due": tick + 2 if self._pace2() else tick, "q": q}
            self._vfut[a["id"]] = self._send(req)
        due = {}
        for key in sorted((k for k, f in st.get("voicing", {}).items() if f["due"] == tick), key=int):
            f, aid = st["voicing"].pop(key), int(key)
            req = MindRequest(**json.loads(f["req"]))
            fut = self._vfut.pop(aid, None)
            reply = due_reply(self.mind, req, fut, replaying=self.expected is not None)
            due[aid] = (f, req, reply)
        if not st.get("voicing", True):
            del st["voicing"]
        return due

    def _voice_request(self, a: dict, q: dict) -> tuple[MindRequest, int]:
        """The request for a queued pass (the teller's line) or turn (the listener's), and its prompt's tokens. The
        prompt is the villager's own, people by name as an answer's, with the SCHEMA line and the tail of its kind."""
        st, agents, tick = self.state, self.state["agents"], self.state["tick"]
        o = agents[q["to"]]
        if q["k"] in PLEAS:
            return self._plea_request(a, o, q)
        c = next(c for c in a["claims"] if c["origin"] == q["origin"])
        claim = claim_yours(c, agents[c["by"]]["name"])
        view = self._view(a, self._occupancy)
        view["voice"] = {"turn": q["k"], "with": o["id"], "claim": c["origin"], "what": c["what"]}
        if q["k"] == "pass":
            src = self.events[q["event"]]  # the talk it passed in, or the `told` of a tell
            asker = src.data.get("for") if src.kind == "told" else None
            tail = pass_tail(o["name"], claim, agents[c["from"]]["name"] if c["hops"] else "",
                             agents[asker]["name"] if asker is not None else "")
            situation = self._situation(a, view, "pass", tail)
            line, attempt = PASS_LINE, PASS_ATTEMPT
        else:
            said = _quotable(self.events[q["event"]].data["says"], SAY_MAX)
            fact = f" You know {agents[c['by']]['name']}." if c["by"] in self._met_in_person(a) else \
                f" You have never met {agents[c['by']]['name']}."
            # Engine 156 (F6): the turn answers the teller's `voiced` line, whose second cause is the talk or `told`
            # it was passed in (_said_pass), the event a claim this telling gave the listener is keyed by
            told_in = self.events[q["event"]].parents[1]
            again = heard_again(c, told_in, agents[c["from"]]["name"], tick)
            first = heard_before(self.events, a["id"], c["origin"], q["event"]) if not again else None
            if first is not None:
                again = f" You heard this already, from {agents[first.actor]['name']} {heard_when(first.tick, tick)}."
            elif not again:  # Engine 158 (§3.4): else the earliest telling the listener's own note names
                earlier = heard_earlier(self.events, a["id"], c["origin"], q["event"], told_in,
                                        len(self._relay()["quote"]))
                if earlier is not None:
                    e, teller = earlier
                    again = f" You heard this already, from {agents[teller]['name']} {heard_when(e.tick, tick)}."
            fact = again + fact
            come = q.get("come")  # relay-3 (R3): what the engine drew at the `told` this turn answers, if it drew
            if come:  # come-held-at-turn: read again at the turn's own tick, which may be ticks after the `told`; a
                # promise to come kept meanwhile (G2), or a draw that ended at a bedtime, no longer holds
                come = self._come_held(a, c["by"])
            asked = HEARD_COME[come].format(asker=agents[c["by"]]["name"]) if come else ""
            situation = self._situation(a, view, "heard", heard_tail(o["name"], said, claim, fact, asked))
            if come:  # the reply's first field, and its one value (llm.schema_for)
                view["voice"]["state"] = [claim_rules.COME_STATE, claim_rules.come_state(come, agents[c["by"]]["name"])]
            elif claim_rules.HEARD_STATES_NOTHING:
                view["voice"]["state"] = list(claim_rules.HEARD_STATE)
            line, attempt = heard_line(view["voice"].get("state") if come else None), HEARD_ATTEMPT
        prompt, counts = assemble_prompt(a, st, q["k"], situation, line=line,
                                         recall=recall_slot(a, st, self.events, q["k"], view))
        view = json.loads(json.dumps(view))  # the mind gets a copy
        return MindRequest(q["k"], a["id"], tick, prompt, prompt_hash(prompt), view, attempt=attempt), sum(counts.values())

    def _voice_says(self, out: dict | None) -> str:
        """The words of a voice reply, as a spoken answer's are kept (Talk._reply): one line, an engine id said
        aloud turned into its name, clipped at a sentence end."""
        said = (out or {}).get("says")
        says = " ".join(said.split()) if isinstance(said, str) else ""
        agents = self.state["agents"]
        says = ID_REF.sub(lambda m: agents[int(m.group(1))]["name"] if int(m.group(1)) < len(agents) else "someone",
                          says)
        return clip_reply(" ".join(says.split()))

    def _voice_land(self, a: dict, f: dict, req: MindRequest, reply, out: dict | None):
        """A voice call's reply lands (called by _commit, in _order): its mind event, found by the tick it was filed
        and its own attempt, then what it comes to."""
        q = f["q"]
        data = {"kind": req.kind, "attempt": req.attempt}
        if req.tick != self.state["tick"]:
            data["filed"] = req.tick
        eid = self._emit_mind(req, reply, data, [q["event"]], f["prompt_tokens"])
        if q["k"] == "pass":
            self._said_pass(a, q, eid, out)
        elif q["k"] == "heard":
            self._said_back(a, q, eid, out)
        else:
            self._said_plea(a, q, eid, out)

    def _far(self, a: dict, o: dict) -> bool:
        """heard-1 (Steering 2026-12-05 10:09Z, plan/relay-2b-notes.md): a line said aloud lands out of reach of the
        one it is said to. The two talked in reach, but pace-2's call is in the air for two ticks, and one of them
        may have walked off meanwhile (in stub worlds on the play flags, 47 of 100 such lines). Such a line is
        written `apart`, as hold-2 writes an answer to a body that walked off: it stays out of the listener's view
        (inhabitant.witnessed, scrub), and a pass so said queues no answer turn. The claim itself moved at the talk,
        in person, so news travels as before; only the words about it don't cross town. Out of reach is the engine's
        own test for a line between the two (Movement._near; Review of #148): together at one place between two
        villagers, as talk needs, and reach where a player's body is on either side (hold-2's `_apart`)."""
        return not self._near(a, o)

    def _said_pass(self, a: dict, q: dict, eid: int, out: dict | None):
        """The teller's line: a `voiced` event, its causes the call, the talk or `told` it was passed in and the
        claim's first cause; and the listener's turn waits, unless the line landed out of reach (heard-1: `apart`,
        no turn). No words, no `voiced` and no turn; nor where a player took either of the two while the call was
        out (pace-2)."""
        says, o = self._voice_says(out), self.state["agents"][q["to"]]
        mute = "body" if self._possessed(a) or self._possessed(o) else None if says else "no words"
        if mute:  # an `unvoiced` reason, not a receipt's `why`
            self._emit("unvoiced", "rule", a["id"], {"to": q["to"], "turn": "pass", "why": mute}, [eid])
            return
        far = self._far(a, o)
        vid = self._emit("voiced", "rule", a["id"], {"to": q["to"], "says": says, "claim": q["origin"], "turn": "pass",
                                                     **({"apart": True} if far else {})},
                         [eid, q["event"], q["origin"]])
        if far:  # said across town: the listener didn't hear it, so it has nothing to answer (its share stays spent)
            return
        self.state.setdefault("voice", []).append({"k": "heard", "by": q["to"], "to": a["id"], "origin": q["origin"],
                                                   "event": vid, **({"come": q["come"]} if q.get("come") else {})})

    def _said_back(self, a: dict, q: dict, eid: int, out: dict | None):
        """The listener's answer: its words back, a second `voiced`, its causes the call, the teller's line it
        answers and the claim's first cause. Words only: they move nothing, start nothing and hold it to nothing,
        whatever they say; no field of the reply but `says` is read. No words, no `voiced`; nor where a player took
        either of the two while the call was out."""
        teller, says = self.state["agents"][q["to"]], self._voice_says(out)
        mute = "body" if self._possessed(a) or self._possessed(teller) else None if says else "no words"
        if mute:
            self._emit("unvoiced", "rule", a["id"], {"to": teller["id"], "turn": "heard", "why": mute}, [eid])
            return
        self._emit("voiced", "rule", a["id"], {"to": teller["id"], "says": says, "claim": q["origin"], "turn": "heard",
                                                **({"apart": True} if self._far(a, teller) else {})},
                   [eid, q["event"], q["origin"]])

    # ------------------------------------------------------------------ contract-3: a plea said aloud, and its answer
    def _plea_lines(self) -> bool:
        """plea-lines: a plea and its answer are said in the engine's own words (`plea_words` 0), not asked of a mind."""
        cp = self._contract_params()
        return cp is not None and not cp["plea_words"]

    def _plea_says(self, a: dict, q: dict) -> str:
        """plea-lines: the words of `a`'s queued plea line or answer `q`, from its `plea` event alone."""
        d, o = self.events[q["origin"]].data, self.state["agents"][q["to"]]
        due = self._due(d["due"])
        return plea_says(o["name"], d["rule"], d["price"], due) if q["k"] == "plea" else \
            plea_back_says(o["name"], d["rule"], d["yes"], d["price"], due)

    def _voice_lines(self):
        """plea-lines: the plea lines filed this tick (_voice_fly) are said, after every voice call's reply lands, in
        _order of who says them and, for one villager, in the order queued."""
        qs, self._vlines = self._vlines, []
        for aid in self._order(sorted({q["by"] for q in qs})):
            for q in (q for q in qs if q["by"] == aid):
                self._said_plea(self.state["agents"][aid], q, None, {"says": self._plea_says(self.state["agents"][aid], q)})

    def _plea_queue(self, x: dict, y: dict, pid: int):
        """contract-3: `x`'s plea `pid` to `y` was settled by rule; its words wait to be said (asker first)."""
        if self._voice() is not None:
            self.state.setdefault("voice", []).append({"k": "plea", "by": x["id"], "to": y["id"], "origin": pid,
                                                       "event": pid})

    def _plea_request(self, a: dict, o: dict, q: dict) -> tuple[MindRequest, int]:
        """The asker's line (`plea`: `a` asked `o`) or the asked one's answer (`plea_back`: `a` was asked by `o`),
        their tails stating the plea and its drawn answer as the `plea` event holds them."""
        st, tick, p = self.state, self.state["tick"], self.events[q["origin"]]
        d = p.data
        due = self._due(d["due"])
        view = self._view(a, self._occupancy)
        if q["k"] == "plea":
            said = plea_said(o["name"], d["rule"], d["price"], due)
            view["voice"] = {"turn": "plea", "with": o["id"], "plea": p.id, "what": plea_words(d["rule"], d["price"], due)}
            situation = self._situation(a, view, "plea", plea_tail(o["name"], said))
            line, attempt = PLEA_LINE, PLEA_ATTEMPT
        else:
            heard = _quotable(self.events[q["event"]].data["says"], SAY_MAX)
            answer = plea_answer(o["name"], d["rule"], d["yes"], d["price"], due)
            view["voice"] = {"turn": "plea_back", "with": o["id"], "plea": p.id, "state": [PLEA_STATE, answer]}
            situation = self._situation(a, view, "plea_back", plea_back_tail(o["name"], heard, answer))
            line, attempt = plea_back_line(view["voice"]["state"]), PLEA_BACK_ATTEMPT
        prompt, counts = assemble_prompt(a, st, q["k"], situation, line=line,
                                         recall=recall_slot(a, st, self.events, q["k"], view))
        view = json.loads(json.dumps(view))
        return MindRequest(q["k"], a["id"], tick, prompt, prompt_hash(prompt), view, attempt=attempt), sum(counts.values())

    def _said_plea(self, a: dict, q: dict, eid: int, out: dict | None):
        """A plea's words land: a `voiced` event, turn `plea` or `plea_back`, citing its call, the line it answers
        (for an answer) and the plea. Words only, as a pass's: the plea was settled by rule as it was made. A plea
        said out of reach (heard-1) gets no answer. plea-lines: an engine line (`eid` None) cites no call."""
        says, o = self._voice_says(out), self.state["agents"][q["to"]]
        mute = "body" if self._possessed(a) or self._possessed(o) else None if says else "no words"
        if mute:
            self._emit("unvoiced", "rule", a["id"], {"to": q["to"], "turn": q["k"], "why": mute},
                       [q["event"] if eid is None else eid])
            return
        far = self._far(a, o)
        parents = ([] if eid is None else [eid]) + ([q["origin"]] if q["k"] == "plea" else [q["event"], q["origin"]])
        vid = self._emit("voiced", "rule", a["id"], {"to": q["to"], "says": says, "plea": q["origin"], "turn": q["k"],
                                                     **({"apart": True} if far else {})}, parents)
        if q["k"] == "plea" and not far:
            self.state.setdefault("voice", []).append({"k": "plea_back", "by": q["to"], "to": a["id"],
                                                       "origin": q["origin"], "event": vid})
