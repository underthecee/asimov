"""mind-wants (Core 1, the mind thread, 2026-12-11; Steering 12:53Z; lesson L64: new prompt lines bring their check-1
rules first): builds c1_ledger-v4-7-wants from the standing check-1 tool v4-7 (sha256 692e27cd). Under the living
stake's triggers "wants" a villager's turn says why it is its turn in new words, and its turns and answers carry
"# What I mean to do"; every one of those lines is read against the log (and the world's state at the prompt's tick,
where the log doesn't carry it). Nothing v4-7 checks changes, but two rules it had for `both` alone now also hold
under `wants` (a tension turn; an arrival whose seek a want woke says no "you meant to"). Usage:
python3 make_tool.py BASE OUT"""
import hashlib
import pathlib
import sys

BASE, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
src = BASE.read_text()
base_sha = hashlib.sha256(src.encode()).hexdigest()
BASES = {"692e27cd": "v4-7", "f83c6c7e": "v4-8",  # v4-8 (standing since 2026-12-11 14:14Z): the same anchors
         "2797b320": "v4-9"}  # v4-9 (standing since 15:12:57Z): the same anchors, and its Log already voids the player's
#   half of a meeting once the villager's clause broke, so v4-8-wants-b's reading of it is left out on it
BASE = BASES[base_sha[:8]]
assert base_sha[:8] in BASES, base_sha


def patch(s, anchor, new, where="before", count=1):
    assert s.count(anchor) == count, (anchor[:80], s.count(anchor))
    if count > 1:  # the last one
        k = s.rindex(anchor)
        return s[:k] + (new + anchor if where == "before" else anchor + new) + s[k + len(anchor):]
    return s.replace(anchor, new if where == "replace" else new + anchor if where == "before" else anchor + new)


out = src

# -- the docstring
out = patch(out, "v4-7 (the check-1 thread, 2026-12-11; Steering 08:08Z and 09:23Z", '''\
v4-7-wants (the mind thread, 2026-12-11; Steering 12:53Z, plan/mind-wants-design.md, lesson L64): v4-7 (sha256
692e27cd) with mind-wants' lines (the living stake's triggers "wants": a villager's own turn comes only from what it
holds, and it keeps intentions). (1) "# What I mean to do", read whole, in a wanting villager's turns and answers: the
intentions the log has it holding before the prompt (each `life` event's `aim`, until its `aim_end`), in the order
they were set, "- <whom>: <its words> (set <when>)"; it is there while it holds one and only then, and in no other
call or villager (`aims/...`). (2) A wanting turn's "Why it is your turn:", each against the `trigger` the log filed
for it at the prompt's tick (who, kind, words) and against what that trigger stands on: an intention it holds ("about
X, you meant to: <its words> (set <when>)"), cited, and not within `press` ticks of being set or of its last wake;
what X did to it, in the occasion's words, citing the event its mood moved on, once, within the occasion's hours, the
detail true of that event (a gift's count, a promise's goods); X here whom it feels strongly about, in Sim._notice's
words for its affinity at that tick, once a person a day; a need past its line at that tick (hunger with no food at
550 + its deliberation threshold / 3, with or without the coin for food; fatigue from 800 - its rest weight;
loneliness from 600 - extraversion / 3 - its belonging weight / 2), once in `press` ticks; and an adult of its family
awake with no food, hungry from max(500, 700 - its kin_care weight / 2), while it holds 2 food or more, once in
`press` ticks. Where X is ("and X is here with you" / "X is not here") is read as a tension's is (`life/want_...`).
(3) Plants: an intention's words, when it was set, where they are, a person's relation, a need swapped for another,
a gift's count; the block's lines dropped, changed, renamed, redated or added; the block missing or stray.

''')

# -- the log: the intentions each villager holds, and what woke it
out = patch(out, "        self.hands = collections.defaultdict(list)  # living-3: said id -> [mind_hands events reading it]\n",
            '''        self.aims = collections.defaultdict(list)  # v4-7-wants: agent -> [{who, do, since, event}] held, as set
        self.wanted = collections.defaultdict(list)  # v4-7-wants: (agent, key) -> [want and aim trigger ids]
''', where="after")
out = patch(out, "        elif k == \"life\":  # v3p: moments set, and moments lapsed\n", '''\
        elif k == "life" and ("aim" in d or "aim_end" in d):  # v4-7-wants: an intention set, or ended
            if "aim" in d:
                self.aims[e.actor].append({**d["aim"], "event": i})
            else:
                self.aims[e.actor] = [x for x in self.aims[e.actor] if x["event"] != d["aim_end"].get("set")]
''')
out = patch(out, "        elif k == \"trigger\":  # v3p: a moment came, and its turn was filed\n", '''\
        elif k == "trigger" and d["when"] in ("want", "aim"):  # v4-7-wants: what it holds woke it; no moment is taken
            self.wanted[(e.actor, d.get("key"))].append(i)
            self.fired[i] = None
''')

# -- the dispatch: the section, read whole, and who carries it
out = patch(out, '''                elif head == "# How you act":
                    self.fields(agent, kind, body, ctx, secs[nowh][0] if nowh else "")
''', '''                elif head == "# What I mean to do":  # v4-7-wants: read whole
                    if (dup, head, kind, body) not in self.seen:
                        self.seen.add((dup, head, kind, body))
                        self.meaning(agent, kind, body, ctx)
''')
out = patch(out, '''            self.feel_presence(agent, kind, "# How I feel" in secs, ctx)
''', '''        if (dup, "aims?", kind) not in self.seen:  # v4-7-wants: who carries the section (the first prompt of a call)
            self.seen.add((dup, "aims?", kind))
            self.aims_presence(agent, kind, "# What I mean to do" in secs, ctx)
''', where="after")

# -- the rules
out = patch(out, "    def waiting(self, h, body, ctx):\n", '''\
    def wanter(self, h):
        """v4-7-wants: whether h's turns come from what it holds (triggers "wants", alive, not held)."""
        return self.life_alive(h) and self.log.living["triggers"] == "wants"

    def aim_lines(self, h, t):
        """v4-7-wants: "# What I mean to do" as the log has it at tick t, in this file's own words."""
        return [f"- {self.log.names[x['who']]}: {x['do']} (set {feel_when(x['since'], t)})" for x in self.log.aims.get(h, [])]

    def meaning(self, h, kind, body, ctx):
        self.cov["aims/block"] += 1
        want = self.aim_lines(h, ctx["tick"]) if kind in ("turn", "answer") and self.wanter(h) else []
        if body.split("\\n") == want:
            return self.ok("aims")
        self.bad("aims", "block", body[:300], ctx, f"log: {want}")

    def aims_presence(self, h, kind, has, ctx):
        want = kind in ("turn", "answer") and self.wanter(h) and bool(self.log.aims.get(h))
        self.cov["aims/presence"] += 1
        if has and not want:
            return self.bad("aims", "stray", "# What I mean to do", ctx, f"kind {kind}")
        if want and not has:
            return self.bad("aims", "missing", "# What I mean to do", ctx, f"log: {self.aim_lines(h, ctx['tick'])}")
        if want:
            self.ok("aims")

    def want_turn(self, h, why, here, awake, ms, ctx):
        """v4-7-wants: a wanting turn's why-line against the trigger the log filed at the prompt's tick and what that
        trigger stands on (see v4-7-wants above). Returns whom the turn is about."""
        L, i, t, cfg, N = self.log, ctx["idx"], ctx["tick"], self.log.living, self.NM
        m7, m8, imp, m9, need, m11 = ms
        m = m7 or m8 or m9 or m11
        who = L.ids[m.group("s")] if m else None
        kind = "aim" if m7 else imp if m8 else "person" if m9 else "kin" if m11 else need
        sub = "aim" if m7 else "impulse" if m8 else kind if kind in ("person", "kin") else "need"
        self.cov["life/want_" + sub] += 1

        def bad(code, why_=""):
            self.bad("life", "want_" + code, why[:240], ctx, why_)
            return who
        trs = [e for e in L.evs(t, i, ("trigger",)) if e.actor == h and e.data["when"] in ("want", "aim")]
        e = trs[-1] if trs else None
        if cfg["triggers"] != "wants":
            return bad("not_wants", f"triggers {cfg['triggers']}")
        if e is None:
            return bad("no_trigger")
        if ("aim" if e.data["when"] == "aim" else e.data.get("kind"), e.data.get("who")) != (kind, who):
            return bad("differs", f"log: {e.data}")
        key = e.data.get("key")
        earlier = [L.ev[j] for j in L.wanted.get((h, key), []) if j < e.id]
        live = self.live.state["agents"] if self.live is not None else None
        if m is not None and "w" in m.groupdict() and m.group("w") is not None:  # where they are, as a tension's
            listed = re.search(rf"{re.escape(m.group('s'))} \\(", here) is not None
            said_here = m.group("w").startswith(", and")
            if who in L.held and live is not None:  # the player's body: at the place, or in reach (Sim._near)
                a_, o_ = live[h], live[who]
                # in the tick's perception (the here list, Sim._view's occupancy at the tick's start), at the place, or
                # in reach: a body that walked off within the tick is still here to the turn (Sim._here; full run at
                # e09e6e9, 2026-12-11 14:16Z)
                if said_here != (listed or o_["place"] is not None and o_["place"] == a_["place"] or self.live._near(a_, o_)):
                    return bad("where", f"the body is {'not ' if said_here else ''}in reach")
            elif who in awake and not said_here or said_here and not (listed or who in L.held or here.count("(") >= 12):
                return bad("where", here[:160])
        if m7:
            held = next((x for x in L.aims.get(h, []) if x["who"] == who), None)
            if held is None:
                return bad("aim_not_held", f"held: {L.aims.get(h, [])}")
            if (m7.group("d"), e.data.get("do")) != (held["do"], held["do"]) or e.parents != [held["event"]]:
                return bad("aim_words", f"log: {held}")
            if m7.group("when") != feel_when(held["since"], t):
                return bad("aim_when", f"set at {feel_when(held['since'], t)}")
            last = max([held["since"]] + [x.tick for x in earlier])
            if t - last < cfg["press"]:
                return bad("aim_too_soon", f"last at tick {last}")
        elif m8:
            src = L.ev[e.parents[0]] if len(e.parents) == 1 and 0 <= e.parents[0] < i else None
            moved = [x for x in L.feels.get(h, ()) if x.id < i and x.parents == e.parents and x.data.get("why") == imp
                     and x.data.get("who") == who]
            if src is None or e.data.get("cites") != src.id or not moved:
                return bad("impulse_no_cause", f"log: {e.data}")
            if any(x.data.get("cites") == src.id for x in earlier):
                return bad("impulse_twice", f"cites {src.id}")
            # a refusal's occasion waits out the deliberation cooldown it came in (Sim._occasion: its tick is
            # max(tick, cooldown_until), and a cooldown runs 12 ticks from a deliberation at or before the refusal),
            # so it may wake the turn up to 2 x LIFE_OCCASION after (full run at e09e6e9, 2026-12-11 14:16Z)
            if t - src.tick > LIFE_OCCASION * (2 if imp == "refused" else 1):
                return bad("impulse_stale", f"event at tick {src.tick}")
            off = self.feel_detail(SimpleNamespace(parents=e.parents, data={"why": imp}), m8.groupdict().get("x"), who, h)
            if off:
                return bad("impulse_detail", off)
        elif m9:
            if re.search(rf"{re.escape(m9.group('s'))} \\(", here) is None and here.count("(") < 12:
                return bad("person_not_here", here[:160])
            if any(x.tick // TPD == t // TPD for x in earlier):
                return bad("person_twice", "once a person a day")
            if live is None:
                self.cov["life/want_person_rel_unread"] += 1
            else:
                aff = live[h]["relationships"].get(str(who), {}).get("affinity", 0)
                if m9.group("rel") != notice_words(aff):
                    return bad("person_rel", f"affinity {aff}")
        else:
            if earlier and t - earlier[-1].tick < cfg["press"]:
                return bad("too_soon", f"last at tick {earlier[-1].tick}")
            if live is None:
                self.cov["life/want_state_unread"] += 1
            else:
                a, sim = live[h], self.live
                w, tr = a["need_weights"], a["traits"]
                if m11:
                    o = live[who]
                    ok = (L.family_of.get(who) == L.family_of.get(h) and who != h and L.role.get(who) not in ("child", "elder")
                          and not o["asleep"] and o["inv"]["food"] == 0 and a["inv"]["food"] >= 2
                          and o["needs"]["hunger"] >= max(500, 700 - w["kin_care"] // 2)
                          and e.data.get("need") == o["needs"]["hunger"])
                    state = f"{L.names[who]}: hunger {o['needs']['hunger']}, {o['inv']['food']} food; its {a['inv']['food']} food"
                elif kind in ("hungry", "hungry_coin"):
                    ok = (a["inv"]["food"] == 0 and a["needs"]["hunger"] >= 550 + a["cognition"]["deliberation_threshold"] // 3
                          and (a["inv"]["coin"] >= sim._price()) == (kind == "hungry_coin"))
                    state = f"hunger {a['needs']['hunger']}, {a['inv']['food']} food, {a['inv']['coin']} coin"
                elif kind == "tired":
                    ok = a["needs"]["fatigue"] >= 800 - w["rest"]
                    state = f"fatigue {a['needs']['fatigue']}, rest weight {w['rest']}"
                else:
                    ok = a["needs"]["loneliness"] >= 600 - tr["extraversion"] // 3 - w["belonging"] // 2
                    state = f"loneliness {a['needs']['loneliness']}"
                if not ok:
                    return bad("state", state)
        self.ok("life")
        return who

''')

# -- the turn's why-lines
out = patch(out, '''        if not m1 and not alive:
            self.bad("life", "turn_not_living", why[:200], ctx, "an own turn of a body the stake doesn't name, or a held one")
''', '''        m7 = re.match(rf"^Why it is your turn: about (?P<s>{N}), you meant to: (?P<d>.*) \\(set (?P<when>today at "
                      rf"\\d\\d:\\d\\d|yesterday|on Day \\d+)\\){where}", why)  # v4-7-wants: what it holds woke it
        m8, imp = None, None
        for kw, pat in FEEL_CAUSE.items():
            mm = re.match(r"^Why it is your turn: " + pat.format(w=rf"(?P<s>{N})") + where, why)
            if mm:
                m8, imp = mm, kw
                break
        m9 = re.match(rf"^Why it is your turn: (?P<s>{N}), whom you (?P<rel>are fond of|like|can't stand|dislike|"
                      r"care about), is here\\.$", why)
        need = WANT_NEED.get(why[len("Why it is your turn: "):])
        m11 = re.match(rf"^Why it is your turn: (?P<s>{N}) of your family is hungry and has no food{where}", why)
''')
out = patch(out, '''        elif m4:
            self.cov["life/beat"] += 1
''', '''        elif m7 or m8 or m9 or need or m11:  # v4-7-wants
            who = self.want_turn(h, why, here, awake, (m7, m8, imp, m9, need, m11), ctx)
''')
TN = '''            if cfg["triggers"] != "both":
                self.bad("life", "tension_not_both", why[:240], ctx, f"triggers {cfg['triggers']}")'''
assert out.count(TN) == 1
out = out.replace(TN, '''            if cfg["triggers"] not in ("both", "wants"):  # v4-7-wants: and under wants
                self.bad("life", "tension_not_both", why[:240], ctx, f"triggers {cfg['triggers']}")''')
assert out.count('''                do = src.data["do"] if src is not None and src.kind == "trigger" else ""''') == 1
out = out.replace('''                do = src.data["do"] if src is not None and src.kind == "trigger" else ""''',
                  '''                do = src.data["do"] if src is not None and src.kind == "trigger" \\
                    and src.data["when"] not in ("want", "aim") else ""  # v4-7-wants: a want's seek meant nothing said''')

# -- a need's words
out = patch(out, "HUNGER_OCC = {\"you are hungry and have no food\": False,", '''\
WANT_NEED = {"you are hungry with no food, and carry enough coin to buy some.": "hungry_coin",  # v4-7-wants
             "you are hungry and have no food.": "hungry", "you are tired.": "tired", "you feel lonely.": "lonely"}
''')

# -- plants
out = patch(out, '''            for wb in secs.get("# What I am waiting for", []) if kind in ("turn", "dawn") else []:
                self._try("life/waits", C.waiting, agent, wb + " and more", ctx)
''', '''            if kind == "turn" and C.log.living and C.log.living.get("triggers") == "wants":  # v4-7-wants
                self.wants_plants(body, agent, kind, {**ctx, "prompt": prompt})
            for ab in secs.get("# What I mean to do", []) if kind in ("turn", "answer") else []:  # v4-7-wants
                al = ab.split("\\n")
                self._try("aims/dropped", C.meaning, agent, kind, "\\n".join(al[:-1]), ctx)
                self._try("aims/words", C.meaning, agent, kind, ab.replace(": ", ": not ", 1), ctx)
                wm = re.search(r"\\(set (today at (\\d\\d):(\\d\\d)|yesterday|on Day (\\d+))\\)", ab)
                if wm:
                    alt = (f"(set today at {(int(wm.group(2)) + 1) % 24:02d}:{wm.group(3)})" if wm.group(2) else
                           "(set today at 12:00)" if wm.group(1) == "yesterday" else f"(set on Day {int(wm.group(4)) + 1})")
                    self._try("aims/when", C.meaning, agent, kind, ab.replace(wm.group(0), alt, 1), ctx)
                sw = self._swap_name(al[0])
                if sw:
                    self._try("aims/who", C.meaning, agent, kind, "\\n".join([sw] + al[1:]), ctx)
                other = next(n for n in self.names if n not in ab)
                self._try("aims/added", C.meaning, agent, kind, ab + f"\\n- {other}: visit them (set today at 08:00)", ctx)
                self._try("aims/missing", C.aims_presence, agent, kind, False, ctx)
            if kind in ("turn", "answer") and "# What I mean to do" not in secs and not (C.wanter(agent) and C.log.aims.get(agent)):
                self._try("aims/stray", C.aims_presence, agent, kind, True, ctx)
''', where="after")
# -- v4-8-wants-b (2026-12-11 14:40Z): a turn's ledger lines drop the player's half of a meeting once the villager's
# clause broke. The engine voids that half then, with no event (Contracts._mine_after, "broke": "void, with no cost and
# no belief, since nobody saw it"), and _owed lists open clauses only, so the turn rightly says nothing of it. v4-8's
# interpret check already skips it (its "What stands between them now:"); life_said did not, and read the void half as
# open (debt/ledger_missing and _extra on wall small34's seed 3 fake fly world at e09e6e9: Rolu Kata's turns after
# contract 6883's breach at tick 403). A world where this never happens reads the same under either tool.
if BASE in ("v4-7", "v4-8"):
    out = patch(out, '''                    if c["by"] == by and c["to"] == to and c["state"] == "open" and c["kind"] == "come"]
''', '''                    if c["by"] == by and c["to"] == to and c["state"] == "open" and c["kind"] == "come"
                    and not (c.get("mine") and any(x["state"] == "broken" for x in rec["clauses"]))]
''', where="replace")
    out = patch(out, "v4-7-wants (the mind thread, 2026-12-11; Steering 12:53Z", '''\
v4-8-wants-b (the mind thread, 2026-12-11 14:40Z): v4-8-wants with one reading fixed in the living turn's ledger lines
(`debt/ledger_...`): the player's half of a meeting is not open once the villager's clause of it broke (the engine
voids it, Contracts._mine_after, as v4-8's interpret check already reads it).

''')

out = patch(out, "    def interp_run(self, prompt, sp, li, eid, tick, idx):\n", '''\
    def wants_plants(self, body, agent, kind, c2):
        """v4-7-wants: a wanting turn's why-line changed by one fact."""
        C = self.chk
        wa = re.search(r"\\nWhy it is your turn: about \\S+ \\S+, you meant to: (.+) \\(set (today at (\\d\\d):(\\d\\d)|yesterday|"
                       r"on Day (\\d+))\\)", body)
        if wa:
            self._try("life/aim_words", C.life, agent, kind, body.replace(
                f"you meant to: {wa.group(1)} (set", f"you meant to: {wa.group(1)} soon (set", 1), c2)
            alt = (f"today at {(int(wa.group(3)) + 1) % 24:02d}:{wa.group(4)}" if wa.group(3) else
                   "today at 12:00" if wa.group(2) == "yesterday" else f"on Day {int(wa.group(5)) + 1}")
            self._try("life/aim_when", C.life, agent, kind, body.replace(f"(set {wa.group(2)})", f"(set {alt})", 1), c2)
        hw = re.search(r"\\nHere with you: (.*)\\n", body)
        wh = re.search(r"\\nWhy it is your turn: .+?(, and (\\S+ \\S+) is here with you|\\. (\\S+ \\S+) is not here; you could go "
                       r"and find them)\\.\\n", body)
        if wh and (hw.group(1) if hw else "").count("(") < 12:
            n = wh.group(2) or wh.group(3)
            alt = f". {n} is not here; you could go and find them" if wh.group(2) else f", and {n} is here with you"
            self._try("life/want_where", C.life, agent, kind, body.replace(wh.group(1) + ".\\n", alt + ".\\n", 1), c2)
        pr = re.search(r"\\nWhy it is your turn: \\S+ \\S+, whom you (are fond of|like|can't stand|dislike|care about), "
                       r"is here\\.\\n", body)
        if pr:
            alt = {"are fond of": "dislike", "like": "can't stand", "can't stand": "like", "dislike": "are fond of",
                   "care about": "can't stand"}[pr.group(1)]
            self._try("life/person_rel", C.life, agent, kind, body.replace(f", whom you {pr.group(1)}, is here",
                                                                           f", whom you {alt}, is here", 1), c2)
        nd = re.search(r"\\nWhy it is your turn: (you are hungry with no food, and carry enough coin to buy some|you are "
                       r"hungry and have no food|you are tired|you feel lonely)\\.\\n", body)
        if nd:
            alt = {"you are hungry with no food, and carry enough coin to buy some": "you are hungry and have no food",
                   "you are hungry and have no food": "you are hungry with no food, and carry enough coin to buy some",
                   "you are tired": "you feel lonely", "you feel lonely": "you are tired"}[nd.group(1)]
            self._try("life/need", C.life, agent, kind, body.replace(nd.group(1), alt, 1), c2)
        gv = re.search(r"\\nWhy it is your turn: \\S+ \\S+ gave you (\\d+) ", body)
        if gv:
            self._try("life/impulse_detail", C.life, agent, kind, body.replace(
                gv.group(0), gv.group(0).replace(f" {gv.group(1)} ", f" {int(gv.group(1)) + 1} ", 1), 1), c2)

''')
# -- v4-8-wants-c (2026-12-11 15:10Z; Phase 4 step 1, the contracts key `cause`; lesson L64): a wanting villager's turn
# about a promise of its own that its rule asked it about (Contracts._keep_decide's `deciding`), and the `keep` it asks
out = patch(out, "v4-8-wants-b (the mind thread, 2026-12-11 14:40Z)" if BASE != "v4-9" else
            "v4-7-wants (the mind thread, 2026-12-11; Steering 12:53Z", ("""\
v4-8-wants-c (the mind thread, 2026-12-11 15:10Z; Phase 4 step 1, joon 13:49Z, plan/three-cores-steering.md; lesson
L64): v4-8-wants-b with the lines""" if BASE != "v4-9" else """\
v4-9-wants-c (the mind thread, 2026-12-11 15:25Z; Phase 4 step 1, joon 13:49Z, plan/three-cores-steering.md; lesson
L64): v4-9 with v4-7-wants' lines, and the lines""") + ''' of the contracts key `cause` (promises kept or broken from a cause). A wanting
villager's turn about a promise of its own, "Why it is your turn: you promised <the clause in the ledger's words at the
prompt's tick>, and whether you keep your word is up to you.", against the `trigger` the log filed for it at that tick
(kind promise, key promise:<contract>:<clause>, citing the `deciding` the rule logged for that clause, and nothing
else): the clause open, owed by the villager to whom the trigger names (never the player's half of a meeting), asked
before the prompt and not yet decided, the prompt's tick before the ask's `until`, in a world with the key, and not
within `press` ticks of the same want's last wake (`life/promise_...`). The reply shape asks "keep", with its line, in
that turn and in no other prompt (`life/keep_...`). Plants: the promise's day and whom; the shape dropped, or stray.

''')
out = patch(out, "        self.hands = collections.defaultdict(list)  # living-3: said id -> [mind_hands events reading it]\n",
            '''        self.asking, self.decided = {}, {}  # v4-8-wants-c: (contract, clause) -> its `deciding`, its `resolved`
        self.cause = bool((pop.get("stakes", {}).get("contracts") or {}).get("cause"))  # v4-8-wants-c: the key
''', where="after")
out = patch(out, '''        if k == "tell":
            self.tells[(e.actor, d["to"], d["for"])].append(i)
''', '''        if k == "deciding":  # v4-8-wants-c: the rule asked a wanting villager about a promise of its own
            self.asking[(d["contract"], d["clause"])] = i
        elif k == "resolved":  # v4-8-wants-c: and the promise was decided, by its turn or by its rule
            self.decided[(d["contract"], d["clause"])] = i
''')
out = patch(out, "def side_words(side, yours=False):\n", r'''def promise_words(c, w, now):
    """v4-8-wants-c: a clause owed to `w`, as its owner's own turn about it says it at tick `now`
    (Contracts._promise_words): a come, or goods brought to a place and hour, "you promised to <the ledger's verb>
    <its place and time>"; goods handed, "you promised w <goods> <due>". None where the goods hold things."""
    side = side_words(c["what"]) if c["kind"] != "come" else ""
    if side is None:
        return None
    if "at" in c or c["kind"] == "come":
        verb = plan_verb(c, w) if c["kind"] == "come" else f"bring {w} {side}"
        return f"you promised to {verb} {cdue(c, c['due'], now)}"
    return f"you promised {w} {side} {cdue(c, c['due'], now)}"


''')
out = patch(out, "    def waiting(self, h, body, ctx):\n", r'''    def promise_turn(self, h, why, ctx):
        """v4-8-wants-c: a wanting turn about a promise of its own (see v4-8-wants-c above). Returns whom it is about."""
        L, i, t, cfg = self.log, ctx["idx"], ctx["tick"], self.log.living
        self.cov["life/want_promise"] += 1
        trs = [e for e in L.evs(t, i, ("trigger",)) if e.actor == h and e.data["when"] in ("want", "aim")]
        e = trs[-1] if trs else None
        who = e.data.get("who") if e is not None else None

        def bad(code, why_=""):
            self.bad("life", "promise_" + code, why[:240], ctx, why_)
            return who
        if cfg["triggers"] != "wants" or not L.cause:
            return bad("no_key", f"triggers {cfg['triggers']}, cause {L.cause}")
        if e is None or e.data.get("kind") != "promise":
            return bad("no_trigger", f"log: {e.data if e is not None else None}")
        km = re.fullmatch(r"promise:(\d+):(\d+)", str(e.data.get("key")))
        rec = L.contracts.get(int(km.group(1))) if km else None
        if rec is None or int(km.group(1)) >= i or int(km.group(2)) >= len(rec["clauses"]):
            return bad("no_clause", f"key {e.data.get('key')}")
        cid, k = int(km.group(1)), int(km.group(2))
        c = rec["clauses"][k]
        if (c["by"], c["to"]) != (h, who) or c["state"] != "open" or c.get("mine"):
            return bad("not_owed", f"clause {c['by']}->{c['to']} {c['state']}{' mine' if c.get('mine') else ''}")
        ask = L.asking.get((cid, k))
        if ask is None or ask >= i or e.data.get("cites") != ask or e.parents != [ask] or L.ev[ask].actor != h:
            return bad("no_ask", f"deciding {ask}; the trigger cites {e.data.get('cites')}, parents {e.parents}")
        dec = L.decided.get((cid, k))
        if dec is not None and dec < i:
            return bad("decided", f"resolved at event {dec}")
        if t >= L.ev[ask].data["until"]:
            return bad("past_until", f"until tick {L.ev[ask].data['until']}")
        earlier = [L.ev[j] for j in L.wanted.get((h, e.data.get("key")), []) if j < e.id]
        if earlier and t - earlier[-1].tick < cfg["press"]:
            return bad("too_soon", f"last at tick {earlier[-1].tick}")
        want = promise_words(c, L.names[who], t)
        if want is None:
            self.cov["life/want_promise_unread"] += 1
        elif why != f"Why it is your turn: {want}, and whether you keep your word is up to you.":
            return bad("words", f"log: {want}")
        self.ok("life")
        return who

''')
out = patch(out, '''        if not m1 and not alive:
            self.bad("life", "turn_not_living", why[:200], ctx, "an own turn of a body the stake doesn't name, or a held one")
''', r'''        m12 = re.match(r"^Why it is your turn: you promised .+, and whether you keep your word is up to you\.$", why)
        if "prompt" in ctx:  # v4-8-wants-c: a promise turn's reply shape asks "keep", with its line, and no other does
            self.cov["life/keep_shape"] += 1
            has, line = '"keep":"yes|no"' in ctx["prompt"], KEEP_LINE in ctx["prompt"]
            if has != line:
                self.bad("life", "keep_line", why[:200], ctx, f"shape {has}, line {line}")
            elif has != bool(m12):
                self.bad("life", "keep_stray" if has else "keep_missing", why[:200], ctx)
            else:
                self.ok("life")
''')
out = patch(out, "        elif m7 or m8 or m9 or need or m11:  # v4-7-wants\n", '''\
        elif m12:  # v4-8-wants-c
            who = self.promise_turn(h, why, ctx)
''')
out = patch(out, "HUNGER_OCC = {\"you are hungry and have no food\": False,", '''\
KEEP_LINE = "- keep: yes if you will keep the promise this turn is about, no if you will not."  # v4-8-wants-c
''')
out = patch(out, r'''        gv = re.search(r"\nWhy it is your turn: \S+ \S+ gave you (\d+) ", body)
''', r'''        pm = re.search(r"\nWhy it is your turn: you promised (.+), and whether you keep your word is up to you\.\n", body)
        if pm:  # v4-8-wants-c
            pw = pm.group(1)
            wm = re.search(r"(today|tomorrow|on Day (\d+))$", pw)
            if wm:
                alt = "tomorrow" if wm.group(1) == "today" else "today" if wm.group(1) == "tomorrow" \
                    else f"on Day {int(wm.group(2)) + 1}"
                self._try("life/promise_when", C.life, agent, kind, body.replace(pw, pw[:wm.start()] + alt, 1), c2)
            sw = self._swap_name(pw)
            if sw:
                self._try("life/promise_who", C.life, agent, kind, body.replace(pw, sw, 1), c2)
            self._try("life/keep_missing", C.life, agent, kind, body, {**c2, "prompt": c2["prompt"].replace(
                ',"keep":"yes|no"', "", 1).replace("\n" + KEEP_LINE, "", 1)})
        elif C.log.cause:
            self._try("life/keep_stray", C.life, agent, kind, body, {**c2, "prompt": c2["prompt"].replace(
                '"aim":"..."', '"aim":"...","keep":"yes|no"', 1) + "\n" + KEEP_LINE})
''')

OUT.write_text(out)
print(base_sha[:8], "->", hashlib.sha256(out.encode()).hexdigest()[:8])
