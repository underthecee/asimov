"""acts (Core 1, the mind thread, 2026-12-11; Phase 4 step 2's mind half, Steering 18:08Z, plan/three-cores-steering.md;
lesson L64: new prompt text brings its check-1 rules first): builds a check-1 tool that reads a world whose `talk`
stake has `acts`, from the standing aim_comes tool, its refgift-today successor, or the original v4-12 and v4-13
bases. In such a world a listener's mind decides a line's ask or sale, and a keyed offer, from the act's record:
its decision's prompt holds the act in the engine's words, the stall's price where food is in it, and what the
villager holds of its own (how it feels about the one asking, a need past its line, family in need, whom it means to
do something about). The tool reads each of those against the log, and an offer the mind decided among the
villager's own acts. Usage: python3 make_acts_tool.py [BASE [OUT]]
Defaults to the bundled c1_ledger-v4-12-apart-aimon-comes.py and writes BASE's name with -acts in the working directory."""
import argparse
import hashlib
from pathlib import Path

kit = Path(__file__).resolve().parent.parent.parent / "docs/handoff/check1-kit"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("base", type=Path, nargs="?", default=kit / "results/tools/c1-ledger/c1_ledger-v4-12-apart-aimon-comes.py")
parser.add_argument("out", type=Path, nargs="?")
args = parser.parse_args()
OUT = args.out or Path(args.base.stem + "-acts.py")
if OUT.exists() and OUT.samefile(args.base):
    parser.error("output would overwrite the sealed input")
raw = args.base.read_bytes()
base_sha = hashlib.sha256(raw).hexdigest()
BASES = {
    "f41a71e74d8637e756db3150f0d1b53530b619acb1ecb754965bf6317c403f52": "v4-12",
    "9888ba9c66771bd8162c662956f3f0c7880eab0cc2dad59e3d468fb667c6d6ef": "v4-13",
    "d991e058b94ff55fe7af77e21f71f4641a87d500c2b83f081a079a60dd47c734": "v4-12-apart-aimon-comes",
    "f3afef7c9b0bc10370f0ae91e3d1170334e96befa21fa364baaaf451edde96be": "v4-12-apart-aimon-comes-refgift-today",
}
if base_sha not in BASES:
    parser.error(f"unsupported ledger SHA256 {base_sha}")
NAME = BASES[base_sha]
src = raw.decode("utf-8")


def swap(s, old, new):
    count = s.count(old)
    if count != 1:
        parser.error(f"expected one anchor, found {count} for {old[:80]!r}")
    return s.replace(old, new)


def patch(s, anchor, new, where="before"):
    return swap(s, anchor, new + anchor if where == "before" else anchor + new)


out = src

# -- the docstring: the paragraph of this version, and the class list
out = patch(out, "v4-12 (the mind thread for the check-1 thread, 2026-12-11 17:17Z; remembered days", f'''\
{NAME}-acts (the mind thread, 2026-12-11; Phase 4 step 2's mind half, Steering 18:08Z, plan/three-cores-steering.md;
lesson L64): {NAME} (sha256 {base_sha[:8]}) with the reads of a world whose `talk` stake has `acts`
(research/mind/make_acts_tool.py). There a decision's prompt ("# Now (decide)") on an act the record holds is read
whole: (1) the act, "X asks you for N of your G now." / "X offers P coin for N of your G now." / "X offers to sell you
N G now for P coin." / "X offers N G for M of your H now.", rendered here from the line or offer X put to the villager
at that tick (a chip's move; a typed line's ask of 1 food, or its sale at the stall's price where `buy` is on; an
offer's terms, one good a side), and its question for that act ("Do you hand it over?", "Do you sell it to them?",
"Do you buy it from them?", "Do you make the trade?") (`acts/act_words`, `acts/question`, `acts/no_record`,
`acts/no_source`); (2) "1 food costs P coin at the stall." exactly where food is in the act, at the price in force
(`acts/stall`); (3) between the two facts and the record line, what it holds of its own, in this order: where its
feelings are kept, "About X: <warmth> <trust> <known> <mood>" as "# How I feel" words them, from the log's moves and
the affinity at the prompt; "You are tired." and "You feel lonely." past a want's need lines; "<Name> of your family is
hungry and has no food." for each adult of its family, apart from X, with no food and hungry past the kin line, while
it holds 2 food or more; "You mean to do something about <Name> (set <when>)." for each intention it holds, as "# What
I mean to do" lists them, never their words (`acts/mind`). text-1's question in such a world only for a sale whose
price no record holds (`acts/text1`); in a world without the key, no act question, stall sentence or mind sentence
(`acts/stray`, read without counting lines, so such a world reads as {NAME} does). An offer the mind decided
(`mind_decide`) is among the villager's own acts as a rolled one is: a met ask given, a no said (asiimov/own_acts.py
from Phase 4 step 2). Plants on a decision's prompt: the act's count, price or good changed, its question swapped,
text-1's question put back, the stall sentence dropped, added or repriced, a need added or dropped, a kin line added,
the About line's mood changed or dropped, an intention's day changed or one added.

''')
out = patch(out, '''            the clock line names it, and "# Earlier" in time order (see v4-12 below).
''', '''  acts      (v4-12-acts) in a world whose `talk` stake has `acts`: a decision's prompt on an act holds the act as the
            line or offer put it, the stall's price where food is in it, and what the villager holds of its own, each
            against the log (see v4-12-acts below).
''', where="after")

# -- the key and what its reads need, from genesis
out = patch(out, '''        self.days = bool((st.get("memory") or {}).get("days"))  # remembered days: the `memory` stake's row
''', '''        self.acts = bool((st.get("talk") or {}).get("acts"))  # v4-12-acts: the talk stake's key
        self.talk_buy = bool((st.get("talk") or {}).get("buy"))  # v4-12-acts: buy-words, a typed line's sale
        self.members = {m: list(f["members"]) for f in pop["families"] for m in f["members"]}  # v4-12-acts: in order
''', where="after")

# -- the act's words, its question, and an offer's terms as a record holds them
out = patch(out, '''KEEP_LINE = "- keep: yes if you will keep the promise this turn is about, no if you will not."  # v4-8-wants-c''', '''
ACTS_Q = {"asks": " Do you hand it over?", "offers_buy": " Do you sell it to them?",  # v4-12-acts: Talk's ACT_QUESTION
          "offers_sale": " Do you buy it from them?", "offers_trade": " Do you make the trade?"}
TEXT1_Q = (" Do you hand it to them now?", " Would you sell it to them now?")  # text-1's decide_ask
ACTS_GOODS = ("food", "coin", "wood", "tools", "hoe", "axe", "remedy")  # interpret.GOODS: the goods a record holds
ACTS_MAX = 20  # acts.MAX_PRICE: the most coin a record's price, or an offer's side, holds
ACTS_BODY = (r"^(?P<head>.*? You carry \\d+ food and \\d+ coin\\.)(?P<stall> 1 food costs (?P<p>\\d+) coin at the stall\\.)?"
             r" (?P<sp>{N}) \\([^)]*\\) is here with you\\. They carry (?:no )?food\\.(?: They look hungry\\.)?(?P<mind>.*?)"
             r"(?P<rec> Today you have given (?P=sp) \\d+ food and refused them \\d+ times\\..*?)"
             r" (?P<act>(?P=sp) (?:asks you for|offers) [^?]+?\\.)(?P<q>(?: Do| Would) you [^?]+\\?)"
             r"(?P<first> thought is what goes through your mind first, in [^.]+\\. Nobody hears it\\.)?"
             r" answer is your own choice: yes or no\\.$")


def acts_side(side):
    """v4-12-acts: an offer's side as an act record holds it: (good, count), () where it is empty, None where no
    record can hold it (two goods, a thing, a count off its list). Derived here apart from asiimov/acts.py."""
    held = {k: v for k, v in (side or {}).items() if v}
    if not held:
        return ()
    if len(held) != 1:
        return None
    (g, n), = held.items()
    if g not in ACTS_GOODS or not isinstance(n, int) or not 1 <= n <= (ACTS_MAX if g == "coin" else 9):
        return None
    return g, n


def acts_of_offer(gives, gets, later):
    """v4-12-acts: the act an offer's terms are, as (act, count, good, price, its count back, its good back), or None:
    terms no record holds (a promise in them, a thing, two goods a side, coin for coin), and a gift (no decision)."""
    g, w = acts_side(gives), acts_side(gets)
    if g is None or w is None or later is not None or not w:
        return None
    if not g:
        return ("asks", w[1], w[0], None, None, None) if w[1] <= 9 else None
    if g[0] == "coin" and w[0] != "coin" and w[1] <= 9:
        return ("offers_buy", w[1], w[0], g[1], None, None)
    if w[0] == "coin" and g[0] != "coin" and g[1] <= 9:
        return ("offers_sale", g[1], g[0], w[1], None, None)
    if "coin" not in (g[0], w[0]) and g[0] != w[0] and g[1] <= 9 and w[1] <= 9:
        return ("offers_trade", g[1], g[0], None, w[1], w[0])
    return None


def acts_of_move(move, price):
    """v4-12-acts: text-1's move as an act: the ask of 1 food, or a buy of 1 food at a price a record holds."""
    if move == "asks_food":
        return ("asks", 1, "food", None, None, None)
    if move == "wants_to_buy_food" and isinstance(price, int) and 0 <= price <= ACTS_MAX:
        return ("offers_buy", 1, "food", price, None, None)
    return None


def acts_words(x, a):
    """v4-12-acts: act x, put by `a`, in the words the one deciding it is shown (an act now, as acts.act_words has it)."""
    act, n, g, p, bn, bg = x
    return (f"{a} asks you for {n} of your {g} now." if act == "asks" else
            f"{a} offers {p} coin for {n} of your {g} now." if act == "offers_buy" else
            f"{a} offers to sell you {n} {g} now for {p} coin." if act == "offers_sale" else
            f"{a} offers {n} {g} for {bn} of your {bg} now.")


def held_answer(dec):
    """v4-12-acts: a held decision's answer, from the log: a roll's (`decided`), or a mind's (`mind_decide`), where
    anything but a parsed yes is a no (Talk._act_decide; asiimov/own_acts.py's decision)."""
    if dec.kind != "mind_decide":
        return dec.data.get("answer")
    try:
        out = json.loads((dec.mind or {}).get("raw_output"))
    except (ValueError, TypeError, RecursionError):
        out = None
    return "yes" if isinstance(out, dict) and out.get("answer") == "yes" else "no"''', where="after")

# -- own acts: an offer the mind decided is held as a rolled one is
out = swap(out, '''                dec = next((self.ev[p] for p in e.parents if self.ev[p].kind == "decided"), None)''',
           '''                dec = next((self.ev[p] for p in e.parents if self.ev[p].kind in ("decided", "mind_decide")), None)''')
out = swap(out, '''                if d.get("apart") or dec.data.get("answer") != "no":''',
           '''                if d.get("apart") or held_answer(dec) != "no":  # v4-12-acts: or the mind's no''')

# -- the reads of a decision's prompt on an act
out = patch(out, '''        if kind in ("answer", "decide"):
            sp = None''', '''        if kind == "decide":
            self.acts_tail(h, body, ctx)  # v4-12-acts
''')
out = patch(out, "    def tail(self, h, kind, body, ctx):\n", r'''    def acts_mind(self, h, sp, i, t):
        """v4-12-acts: what Living._act_mind says of h's own on sp's act, rebuilt from the log (feelings, intentions)
        and the state at the prompt (affinity, needs, holdings), apart from asiimov/sim_living.py; None unread."""
        L = self.log
        if self.live is None:
            return None
        live = self.live.state["agents"]
        a, out = live[h], []
        if self.feeler(h):
            aff = a["relationships"].get(str(sp), {}).get("affinity", 0)
            out.append(f"About {L.names[sp]}: {feel_warmth(aff)} {feel_trust(self.feel_sum(h, 'trust', sp, i))} "
                       f"{feel_known(self.feel_sum(h, 'known', sp, i) or 0)} "
                       f"{feel_mood(self.feel_sum(h, 'mood', None, i) or 0)}")
        w, tr, n = a["need_weights"], a["traits"], a["needs"]
        if n["fatigue"] >= 800 - w["rest"]:
            out.append("You are tired.")
        if n["loneliness"] >= 600 - tr["extraversion"] // 3 - w["belonging"] // 2:
            out.append("You feel lonely.")
        if a["inv"]["food"] >= 2:
            for m in L.members.get(h, ()):
                o = live[m]
                if m not in (h, sp) and o["inv"]["food"] == 0 and L.role.get(m) not in ("child", "elder") \
                        and o["needs"]["hunger"] >= max(500, 700 - w["kin_care"] // 2):
                    out.append(f"{L.names[m]} of your family is hungry and has no food.")
        for x in L.aims.get(h, []):
            out.append(f"You mean to do something about {L.names[x['who']]} (set {feel_when(x['since'], t)}).")
        return "".join(" " + s for s in out)

    def acts_tail(self, h, body, ctx):
        """v4-12-acts: a decision's prompt read whole (see v4-12-acts above). In a world without the key it only
        reports what can't be there, and counts nothing else."""
        L, i, t = self.log, ctx["idx"], ctx["tick"]
        rx = self.cache.get("acts_rx")
        if rx is None:
            rx = self.cache["acts_rx"] = re.compile(ACTS_BODY.format(N=self.NM))
        m = rx.match(body)
        if m is None:
            return self.bad("acts", "unparsed", body[-240:], ctx)
        q = m.group("q")
        if q not in TEXT1_Q and q not in ACTS_Q.values():
            return self.bad("acts", "unparsed", m.group("act") + q, ctx, "a question neither text-1's nor an act's")
        if not L.acts:
            if q in ACTS_Q.values() or m.group("stall") or m.group("mind"):
                return self.bad("acts", "stray", (m.group("stall") or "") + m.group("mind") + m.group("act") + q, ctx,
                                "a world without the key")
            return
        sp = L.ids[m.group("sp")]
        srcs = [e for e in L.evs(t, i, ("said", "offered")) if e.actor == sp and e.data.get("with") == h]
        src = srcs[-1] if srcs else None
        if src is None:
            return self.bad("acts", "no_source", m.group("act"), ctx, "no line or offer of theirs to it this tick")
        if src.kind == "offered":
            want = [acts_of_offer(src.data["gives"], src.data["gets"], src.data.get("later"))]
        elif src.data.get("move"):
            want = [acts_of_move(src.data["move"], src.data.get("price"))]
        else:  # a typed line: its ask, and where buy-words is on its sale at the stall's price as said
            want = [acts_of_move("asks_food", None)] + ([acts_of_move("wants_to_buy_food", L.price)] if L.talk_buy else [])
        want = [x for x in want if x is not None]
        self.cov[f"acts/{src.kind}" + ("_move" if src.kind == "said" and src.data.get("move") else "")] += 1
        if q in TEXT1_Q:
            if want or src.kind != "said" or not src.data.get("move"):
                return self.bad("acts", "text1", m.group("act") + q, ctx, f"the record holds {want}")
            self.cov["acts/text1_unheld"] += 1
            if m.group("stall") or m.group("mind"):
                return self.bad("acts", "stray", (m.group("stall") or "") + m.group("mind"), ctx, "text-1's prompt")
            return self.ok("acts")
        if not want:
            return self.bad("acts", "no_record", m.group("act"), ctx, f"{src.kind} {src.id}: {src.data}"[:200])
        said = {acts_words(x, L.names[sp]): x for x in want}
        x = said.get(m.group("act"))
        if x is None:
            return self.bad("acts", "act_words", m.group("act"), ctx, f"log: {list(said)}")
        self.cov["acts/" + x[0]] += 1
        if q != ACTS_Q[x[0]]:
            return self.bad("acts", "question", m.group("act") + q, ctx, f"log: {ACTS_Q[x[0]]}")
        food = "food" in (x[2], x[5])
        if food != bool(m.group("stall")):
            return self.bad("acts", "stall", m.group("stall") or "(none)", ctx, f"food in the act: {food}")
        if food and L.price is None:
            self.cov["acts/stall_unread"] += 1
        elif food and int(m.group("p")) != L.price:
            return self.bad("acts", "stall", m.group("stall"), ctx, f"log: {L.price} coin")
        exp = self.acts_mind(h, sp, i, t)
        if exp is None:
            self.cov["acts/mind_unread"] += 1
        else:
            got = m.group("mind")
            for k, s in (("about", "About "), ("tired", "You are tired."), ("lonely", "You feel lonely."),
                         ("kin", " of your family is hungry"), ("aim", "You mean to do something about ")):
                self.cov[f"acts/mind_{k}"] += got.count(s)
            if got != exp:
                return self.bad("acts", "mind", got[:300] or "(none)", ctx, f"log: {exp[:300] or '(none)'}")
        self.ok("acts")

''')

# -- the plants: a decision's prompt on an act, changed by one fact
out = patch(out, '''            if kind == "answer":  # v4-7, two-way: the tail's comes and unheld lines
''', r'''            if kind == "decide" and C.log.acts:  # v4-12-acts
                self.acts_plants(body, agent, kind, ctx)
''')
out = patch(out, "    def tw_plants(self, body, agent, kind, ctx):\n", r'''    def acts_plants(self, body, agent, kind, ctx):
        """v4-12-acts: a decision's prompt on an act changed by one fact (see v4-12-acts above)."""
        C = self.chk
        m = re.compile(ACTS_BODY.format(N=C.NM)).match(body)
        if m is None or m.group("q") not in ACTS_Q.values():
            return
        act, q, sp = m.group("act"), m.group("q"), m.group("sp")

        def put(fam, a, b):
            if a in body:
                self._try(fam, C.tail, agent, kind, body.replace(a, b, 1), ctx)
        n = re.search(r"(?:for|sell you|offers) (\d) (?!coin)", act)
        if n and int(n.group(1)) < 9:
            put("acts/count", act, act[:n.start(1)] + str(int(n.group(1)) + 1) + act[n.end(1):])
        p = re.search(r"(\d+) coin", act)
        if p:
            put("acts/price", act, act[:p.start(1)] + str(int(p.group(1)) + 1) + act[p.end(1):])
        g = re.search(r"of your (\w+) now\.$", act) or re.search(r"sell you \d (\w+) now", act)
        if g:
            other = next(x for x in ACTS_GOODS if x not in (g.group(1), "coin"))
            put("acts/good", act, act[:g.start(1)] + other + act[g.end(1):])
        put("acts/question", act + q, act + next(x for x in ACTS_Q.values() if x != q))
        put("acts/text1", act + q, act + (TEXT1_Q[0] if q == ACTS_Q["asks"] else TEXT1_Q[1]))
        if m.group("stall"):
            put("acts/stall_dropped", m.group("stall"), "")
            put("acts/stall_price", m.group("stall"), f" 1 food costs {int(m.group('p')) + 1} coin at the stall.")
        else:
            head = m.group("head")
            put("acts/stall_added", head, head + f" 1 food costs {C.log.price or 4} coin at the stall.")
        mind = m.group("mind")
        tail = " Today you have given " + sp + " "
        for need in ("You are tired.", "You feel lonely."):
            if f" {need}" in mind:
                put("acts/need_dropped", f" {need}", "")
            else:
                put("acts/need_added", tail, f" {need}" + tail)
        h = C.log.names.get(agent)
        kin = next((C.log.names[x] for x in C.log.members.get(agent, ()) if C.log.names[x] not in (h, sp)
                    and f"{C.log.names[x]} of your family" not in mind), None)
        if kin is not None:
            put("acts/kin_added", tail, f" {kin} of your family is hungry and has no food." + tail)
        ab = re.search(r"(You feel (?:low|a little low|steady|good|very good)\.)(?= |$)", mind)
        if ab:
            moods = ["You feel low.", "You feel a little low.", "You feel steady.", "You feel good.", "You feel very good."]
            put("acts/about_mood", mind, mind.replace(ab.group(1), moods[(moods.index(ab.group(1)) + 2) % 5], 1))
        about = re.search(rf" About {re.escape(sp)}: [^.]+\. [^.]+\. [^.]+\. You feel [^.]+\.", mind)
        if about:
            put("acts/about_dropped", about.group(0), "")
        aim = re.search(r" You mean to do something about (\S+ \S+) \(set ([^)]+)\)\.", mind)
        if aim:
            when = aim.group(2)
            new = "yesterday" if when.startswith("today") else "today at 06:00"
            put("acts/aim_when", aim.group(0), aim.group(0).replace(f"(set {when})", f"(set {new})", 1))
        other = next((x for x in self.names if x not in (h, sp) and f"about {x} (set" not in mind), None)
        if other is not None:
            put("acts/aim_added", tail, f" You mean to do something about {other} (set today at 06:00)." + tail)

''')

compile(out, str(OUT), "exec")
built = out.encode("utf-8")
OUT.write_bytes(built)
print(base_sha[:8], "->", hashlib.sha256(built).hexdigest())
