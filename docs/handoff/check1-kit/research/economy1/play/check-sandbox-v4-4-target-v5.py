"""target (check 1, the check-1 thread 2026-12-11; Steering 06:00Z, plan/neon-audit-steering.md point 1: "The target
world is `--sandbox` plus `--living`"): check-sandbox-v4-3-literal.py beside it with one change: it runs with the
living stake (--stake living=...), and every other stake must be the --sandbox world's.

check-sandbox-v4-3-literal.py (check 1's v4-3, the check-1 thread 2026-12-11): check-sandbox-v4-3.py beside it with
--sandbox as it ships. No key the preset leaves off is turned on: OFF_FLAGS is empty, the goods stake is the preset's,
there is no plans_bring and no split, and it runs with no --stake (no living). `buy` is the preset's `typed_buy`. The
player is the same one: it types, buys, pays and walks; its named buys need split, so none happen here.

check-sandbox-v4-3.py (check 1's v4-3, the check-1 thread 2026-12-11; Steering 02:46Z, plan/living-main-steering.md
"Check 1 v4-2"): check-sandbox-v4.py beside it (sha256 56ca418b) with one change: preset_stakes() takes the preset's
`typed_buy` (the two-step buy, in --sandbox from #227 on) off the preset, so a checkout whose preset holds it is read;
`buy` is on here either way. Run with --stake living='{"who": 0, "triggers": "both"}'.

check-sandbox-v4.py (check 1's v4, the check-1 thread 2026-12-11; Steering 2026-12-10 17:41Z,
plan/living-main-steering.md "B. Check 1 tools": "runs the standing sets with --sandbox and every off key on"):
check-sandbox-buy-2.py beside it (sha256 5eb87198) with these changes, so one world holds what each key's own script
put in it.
(1) The world is `asiimov.live --sandbox` with every key the preset leaves off turned on: talk `buy` (--typed-buy),
goods `choose`, `work` and `wear` (--goods-choose, --goods-work, --goods-wear), contracts `plans_bring`
(--contracts-plans-bring), and goods `split` (--goods-split) where the checkout has it; `answers`, `hands` and the
hold's `stride` are read off the preset (check-sandbox-typed-2.py). The `living` stake comes from the tool's own
--stake (who 0, triggers both), as check-sandbox-living-3.py has it. The genesis check holds each world to the stakes
of `asiimov.live --sandbox` started with those same off flags (and the tool's --stake), nothing added by hand.
(2) The player also walks as check-sandbox-stride.py's does (sha256 de76e0ce): two stamped walks on the three ticks an
hour the script leaves free, to a keyed tile within 5 tiles of where it keeps itself, back on the third; a walk's
stand counts as free. Counts: `walks`.
(3) In a world whose goods hold `split`, every other buy_good names one of the maker's goods, by turns over what that
maker makes, as check-split.py (sha256 ff8804db) does.
The typing, buying and paying player is check-sandbox-buy-2.py's, whose note follows.

check-sandbox-buy-2.py (buy-words, PR #218 on engine 100; Steering 2026-12-11 00:11Z: "before merge, run check 1
with both `buy` and `hands` on, under a tool that reads the whole-price note"): check-sandbox-typed.py beside it
(sha256 e5233ab2) with these changes. (1) preset_stakes() adds `buy` to the two typed-acts keys and reads the preset's
`hold_stride` (stride-1, in --sandbox since engine 99) as check-sandbox-stride.py does; the genesis check holds the
world to `asiimov.live --sandbox`'s stakes plus `answers`, `hands` and `buy`. (2) The hourly line is, by turns of six,
the food ask, the tell, "Here, take 1 food", "Here, take 2 coin", "Can I buy some food from you?" and "Can I buy some
food? Here, take 2 coin." (the line that both pays and asks to buy). (3) The `fake` server answers every other `buy`
reading, by the prompt's own key, with the five facts of a buy (asiimov.llm.BUY_IS), as check-sandbox-buy.py v2 did,
and fills the rest (and the `hands` reading) by its keyed pick, so its worlds hold gifts on buy lines, sales that net
them, and lines read as a buy that bought nothing and hand their gift back. (4) `goods_sent` also counts the sale's
rolls, readings, answers and deals ("buy:..."), the sales a gift paid toward ("buy:paid"), and the hand-backs
("buy:back:<why>"), read from the log. fake_model.py is unchanged. (5) With BUY2_PAID=1 in the environment (the
paid set), the `fake` server reads every "Can I buy some food? Here, have some coin." as a gift of 2 coin, so sales that
the line's own gift paid toward (and their whole-price notes) are common.

check-sandbox-typed.py (typed-acts, engine 98; the free-body thread 2026-12-10, Steering 14:52Z: "Check 1 at 0 with
both keys on"): check-sandbox-free.py beside it (sha256 c4aa11b5) with three changes. (1) preset_stakes() adds the
talk stake's two typed-acts keys, `answers` and `hands`, to the preset's, and the genesis check holds the world to
`asiimov.live --sandbox`'s stakes plus those two keys and nothing else. (2) The scripted player types: while a
villager's ask stands with its body and the asker is in reach it answers in words, "Yes, take it." and "No, I can't
spare any." by turns; its hourly line is, by turns of four, the food ask, the tell, "Here, take 1 food" and "Here,
take 2 coin"; and where it owes someone in reach coin alone, 1 to 9 of it, every other time it pays by the words
"Here, take N coin" (the rule of the ledger makes that its settle) and else by the settle act as before. (3) Each
world's `goods_sent` also counts, under "typed:ACTION:WHY", every receipt a reading sent, read from the log. (4)
Steering 15:24Z to 16:00Z: every third standing ask is answered by the chip (agree), once every four hours it taps a
chip's gift (give_food and give_coin by turns), and whenever an act of its own (a chip, a settle, a typed yes) has
just handed someone in reach a good, inside the hour the mark lasts, it says
"Here, take 1 food|coin" to them next, that good and the other by turns; `goods_sent` counts those lines under
"typed:tapped:nothing|sent", and under "typed:converse_skipped" the converse checks invariants.typed_violations skipped. The
`stub` and `hears` minds read these lines by StubMind's stand-in; the `fake` server fills the two readings' grammars
by its keyed pick, so its worlds hold readings of every kind. fake_model.py is unchanged.

check-sandbox-free.py (free-body thread 2026-12-10, Steering 14:08Z): check-sandbox.py beside it
(sha256 86e190cc) with one change: preset_stakes() also reads the preset's `hold_free` (engine 96, PR #212) and passes
it to persist.start as `free`. The scripted player is unchanged; its body, held free, is awake through the night.

check-sandbox.py (economy thread 2026-12-10, Steering 07:05Z): check-stall.py with one change. Each world takes its
stakes from the launcher's own preset (asiimov.live.SANDBOX, mapped as asiimov.live.main maps its flags) and asserts
that its genesis stakes equal those of a world started by `asiimov.live --sandbox` itself. Run it with NO --stake.

economy-1 step 3a, the player's side (the economy thread, 2026-12-10): check.py (sha256 ba2ad78e) with a player who
also trades at the goods stall. Changes, all in world(): from 08:00 to 14:00 the body goes to the market, not the
plaza (a walk holds it about three hours, so it stands there for some three of its hourly goods turns a day), and
there its goods act (t % 6 == 4) is, turn about by its own count, buy_at_stall of a good the stall holds and it can
pay for, or sell_at_stall of a good in its hands the stall has room for; whichever the turn can't do, it does the
other. In a world with no goods stall nothing differs from
check.py, whose docstring follows.

economy-1 step 2a (the economy thread, 2026-12-09): research/preplay-70/check.py with a player who also deals in
goods, for check 1's tool (c1_ledger-v3i.py --pre70 THIS FILE --stake goods=...; Steering 13:25Z point 5). Changes from
the original, all in world(): the body is kept in the plaza (every trade passes there), not the market; and at one
tick an hour the play-70 script leaves free (t % 6 == 4) it does, by turns and where its view allows: buy_good from a
maker in reach, a gift of one unit of a good it holds, an offer of coin for a maker's good, an offer of a good it
holds for coin; and it takes a remedy it holds when it is sick (t % 6 == 5). In a world without goods none of these
is sent. Everything else is the original, whose docstring follows.

Pre-play integration check on engine 70 (Steering 2026-12-05 19:45Z), the 66 check's form (research/preplay-66/)
with joon's play-70 flags: `--contracts-vows` added (G2, 67; come-2, 68), and one count for day-label (69) and
core-day (70): every prompt any mind is asked is read for lines whose own day and time fall after that prompt's
"# Now" (`after_now`, which should be 0). $0, no model called.
Changes from the 66 tool: persist.start(..., vows=True); `hears` and `fake` sometimes say "I'll come find you later."
in an answer (keyed on the prompt, 1 in 4) and read a `vow` yes only where the reply read says "come find you", so the
come-clause path runs (StubMind reads no vow, so `stub` makes none); counts of vow readings, clauses, kept and broken.

Original 66 docstring follows.
Run with an explicit checkout, from any directory:
    python3 -I check.py --checkout CHECKOUT [--seeds 1 2 3 4 5 6] [--days 3] [--agents 100] [--out FILE]

Each world is a new live world on joon's play flags, built as asiimov.live builds it for
`--sandbox --relay-come --contracts --contracts-propose` (persist.start: things, hold, typed, private consent, relay
with voice and come, contracts with propose). `--answer-first` and `--plan-lane 8` say how an llm mind is served;
a stub mind calls no server, so they change nothing here.

A player body (the first awake adult at a workplace at 07:10, day 1) is possessed, walked to the market and kept
there. Every sixth tick (an hour) while awake and not borrowing it says one line to someone in reach, by turns "Could you spare me something to eat?"
and "Tell NAME to come find me." From 08:00 each day, every other hour until one lends (three tries at most), it borrows: 1 food now for the stall's price + 2 coin by
the next noon or dusk at least 8 ticks off, from someone in reach it has no open promise with. While it owes, it seeks
the one it owes and settles as soon as they are in reach. Every tick runs under invariants.Checker (food, coin and
chest ledgers, state, log, presence, things, deals, promises, relay, come, voice, answers). Each world is then
replayed from its log (replay.replay: every event must match).

Minds (arms):
  stub   StubMind as the single-PR sizings ran it: it hears no ask for food in a typed line (gives "nothing"), so
         no food moves on a typed ask and T1 is never listed.
  hears  StubMind whose answer to a typed line that offers a give hears food where the line says food or eat
         (as a model would on these asks); its private decisions stay StubMind's (agreeableness over 500).
Each mind runs twice per seed: `fly` (the build) and `block` (sim.FLOWN set back to ("plan", "reflect")), for the
stale share as research/deliberate-fly/sizing.py reads it (fail share fly less block, a rate against a rate).

Counts per world: logged errors (any "error" key in an event's data or mind record) by event kind (L53); invariant
breaches; replay identity; come draws (new draws, yes, no), came, lapsed; T1 promises (proposed contracts), kept,
broken by why; villager mends meant and made; the player's loans made, kept, broken; voiced lines, those marked
`apart`, and unmarked ones whose pair was not _near as they landed (heard-1 says 0); deliberations after the possess,
acted, failed by why.
"""
import argparse
import collections
from contextlib import redirect_stdout
from functools import cache
from io import StringIO
import hashlib
import json
import os
import re
import sys
import tempfile
import time


def load(checkout):
    sys.path.insert(0, checkout)
    global persist, S, THING_DEFAULTS, talk_params, StubMind, MindReply, Checker, replay, contracts
    from asiimov import persist, contracts  # noqa
    from asiimov import sim as S  # noqa
    from asiimov.live import THING_DEFAULTS, talk_params  # noqa
    from asiimov.minds import StubMind, MindReply  # noqa
    from asiimov.invariants import Checker  # noqa
    from asiimov.replay import replay  # noqa
    global bounds
    from asiimov.worldmap import bounds  # noqa  (v4: the walking player)
    # (3): every other `buy` reading, by the prompt's own key, answers the five facts of a buy (asiimov.llm.BUY_IS);
    # the fake server's keyed pick fills each fact on its own and would make a buy of almost no line
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # the fake server beside this script
    import fake_model
    from asiimov.llm import BUY_IS, BUY_READ
    fill0 = fake_model.fill

    def fill(schema, text, key=None, salt=""):
        if list(schema.get("properties", {})) == [k for k, _ in BUY_READ] and fake_model.h(text, "buy") % 2 == 0:
            return dict(BUY_IS)
        if PAID and list(schema.get("properties", {})) == ["act", "owed", "hands", "count"] \
                and "Can I buy some food? Here, have some coin." in text:  # --paid: that line's gift, every time
            return {"act": "gives now", "owed": "no", "hands": "coin", "count": "2"}
        return fill0(schema, text, key, salt)
    fake_model.fill = fill


PAID = os.environ.get("BUY2_PAID") == "1"  # (5) the paid set: every "Can I buy some food? Here, have some coin." hands 2 coin
FOOD_ASK = "Could you spare me something to eat?"
COME_LINE = "I'll come find you later."  # fake_model says the same

# day-label (69) and core-day (70): a line in a prompt that names its own time (a "# Today" note "- HH:MM", or
# "- day N HH:MM" from day-label on; "# Earlier" "- [n] day N HH:MM"; a dated core line) is read against the prompt's
# own "# Now" ("Day N, HH:MM"; days counted from 1 in both). "# Today's plan" holds ranges, not times, and is left out.
NOW_RE = re.compile(r"^# Now[^\n]*\nDay (\d+), (\d\d):(\d\d)", re.M)
STAMP_RE = re.compile(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d)\b(.*)$", re.M)
SKIP = ("Today's plan", "Now")
TIMES = collections.Counter()
TIME_SAMPLES = []
BARE_SAMPLES = []
TLOCK = __import__("threading").Lock()


def read_times(kind, prompt):
    now = NOW_RE.search(prompt)
    c = collections.Counter()
    c["prompts"] += 1
    if not now:
        c["prompts_no_now"] += 1
    else:
        n = (int(now.group(1)), int(now.group(2)) * 60 + int(now.group(3)))
        if "\n# Today\n" not in prompt and "\n# Earlier\n" in prompt:
            c["prompts_today_heading_clipped"] += 1
            c["today_heading_clipped_kind:" + kind] += 1
        for sec in re.split(r"^# ", prompt, flags=re.M)[1:]:
            head, _, body = sec.partition("\n")
            head = re.sub(r" \(.*\)$", "", head.strip())
            if head in SKIP:
                continue
            for m in STAMP_RE.finditer(body):
                if m.group(1) is None and head != "Today":
                    c["bare_outside_today"] += 1
                    c["bare_outside_today:" + head] += 1
                    if len(BARE_SAMPLES) < 10:
                        BARE_SAMPLES.append({"kind": kind, "now": list(n), "section": head, "line": m.group(0)[:160]})
                    # memory._clip keeps a section's last 1600 characters, so a long "# Today" loses its heading
                    # and its lines then stand under "# Earlier"; they are today's notes, read against now's day
                d = int(m.group(1)) if m.group(1) else n[0]
                at = (d, int(m.group(2)) * 60 + int(m.group(3)))
                c["lines"] += 1
                c["lines:" + head] += 1
                c["lines_kind:" + kind] += 1
                if at > n:
                    c["after_now"] += 1
                    c["after_now:" + head] += 1
                    c["after_now_kind:" + kind] += 1
                    if len(TIME_SAMPLES) < 20:
                        TIME_SAMPLES.append({"kind": kind, "now": list(n), "section": head, "line": m.group(0)[:160]})
    with TLOCK:
        TIMES.update(c)


def watch_prompts(mind):
    """Read every prompt a mind is asked (the stub's and the fake server's alike) before it answers."""
    for m in (mind, getattr(mind, "hear", None)):
        if m is None or not hasattr(m, "decide"):
            continue
        d = m.decide

        def decide(req, d=d):
            read_times(req.kind, req.prompt)
            return d(req)
        m.decide = decide
    return mind


def hears_cls():
    class Hears(StubMind):
        """StubMind, but a typed line that asks for food is heard as one (the answer's `gives`)."""
        model = "stub-hears-v0"

        def decide(self, req):
            reply = StubMind.decide(self, req)
            v = req.view
            if req.kind == "answer" and v.get("gives") and not v.get("answers") and not v.get("trade"):
                line = str((v.get("occasion") or {}).get("detail", "")).lower()
                out = json.loads(reply.raw_output)
                if re.search(r"\b(food|eat)\b", line) and "food" in v["gives"]:
                    out["gives"] = "food"
                return MindReply(json.dumps(out, sort_keys=True), self.model, reply.sampling, reply.finish_reason)
            if req.kind == "vow":  # G2: a reply that says it will come find the player is read as a promise to come
                said = re.search(r'said to [^:]*: "(.*)"\n', req.prompt)
                yes = bool(said and "come find you" in said.group(1).lower())
                return MindReply(json.dumps({"come": "yes" if yes else "no"}), self.model, reply.sampling,
                                 reply.finish_reason)
            if req.kind == "answer" and int(req.prompt_hash[:8], 16) % 4 == 0:
                out = json.loads(reply.raw_output)
                if "says" in out:
                    out["says"] = out["says"] + " " + COME_LINE
                    return MindReply(json.dumps(out, sort_keys=True), self.model, reply.sampling, reply.finish_reason)
            return reply
    return Hears


def errors(x, path, out):
    if isinstance(x, dict):
        for k, v in x.items():
            if k == "error" and v:
                out.append((path, str(v)[:160]))
            else:
                errors(v, path + "." + str(k), out)
    elif isinstance(x, list):
        for v in x:
            errors(v, path, out)


def slot(tick, day):
    d = contracts.next_slot(tick, day)
    while d - tick < contracts.DUE_MIN + 2:
        d = contracts.next_slot(d, day)
    return d


FAKE = {}


def fake_mind():
    """`fake`: the llm mind as asiimov.live builds it for joon's flags (--answer-first, --plan-lane 8, temperature 0.7,
    a Hearer on the same model in a typed world), against fake_model's local server."""
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fake_model
    from asiimov.llm import LLMMind, Hearer
    if "url" not in FAKE:
        FAKE["srv"], FAKE["url"] = fake_model.start()
        FAKE["mod"] = fake_model
    m = LLMMind(FAKE["url"], "fake/model", temperature=0.7, api_key="k", answer_first=True, plan_lane=8)
    m.hear = Hearer(m)
    return m


def walk_counts(ev):
    """stride-1: the scripted player's stamped walks, from the log: how many, how many reached the tile they named,
    the tiles walked, and how many left or entered a place."""
    c = collections.Counter()
    for e in ev:
        if e.kind == "act" and e.data.get("action") == "walk" and "w" in e.data:
            c["sent"] += 1
            m = ev[e.id + 1] if e.id + 1 < len(ev) else None
            if m is None or m.kind != "moved" or m.parents != [e.id]:
                c["refused"] += 1
                continue
            c["reached"] += m.data["pos"] == e.data["to"]
            c["tiles"] += abs(m.data["pos"][0] - m.data["from"][0]) + abs(m.data["pos"][1] - m.data["from"][1])
            c["in_the_open"] += m.data["place"] is None
    return dict(c)


@cache
def has_flag(flag):
    """Probe the checkout selected by load(), even when its parser lives outside live.main."""
    from asiimov import live
    with redirect_stdout(StringIO()) as output:
        try:
            live.main(["--help"])
        except SystemExit as exc:
            if exc.code != 0:
                raise
    text = re.sub(r"\x1b\[[0-9;]*m", "", output.getvalue())
    found = set(re.findall(r"^  (--[\w-]+)", text, re.MULTILINE))
    if "--out" not in found:
        raise SystemExit("has_flag: could not read asiimov.live --help")
    return flag in found


def has_split():
    """v4: a checkout whose goods stake takes `split` (make work real step 3b) and whose launcher has --goods-split."""
    import inspect
    from asiimov import goods
    return "split" in inspect.signature(goods.stake).parameters and has_flag("--goods-split")


OFF_FLAGS = []  # v4-3-literal: --sandbox as it ships


def preset_stakes():
    """check-sandbox: persist.start's stake arguments read off the launcher's own preset (asiimov.live.SANDBOX), by
    the mapping asiimov.live.main uses for its flags. Nothing here names a stake that the preset doesn't."""
    from asiimov import live
    from asiimov.goods import stake as goods_stake
    P = dict(live.SANDBOX)
    return dict(talk=talk_params(P.pop("consent"), P.pop("typed"), answers=P.pop("typed_answers"),
                                 hands=P.pop("typed_hands"), buy=P.pop("typed_buy", False)),  # v4-3-literal: the preset's keys
                things=json.loads(json.dumps(THING_DEFAULTS)) if P.pop("things") else None, hold=P.pop("hold"),
                free=P.pop("hold_free"),  # free-body (engine 96): the one change from check-sandbox.py
                stride=P.pop("hold_stride"),  # stride-1 (engine 99), as check-sandbox-stride.py
                relay=P.pop("relay"), voice=P.pop("relay_voice"), contracts=P.pop("contracts"),
                come=P.pop("relay_come"), propose=P.pop("contracts_propose"), vows=P.pop("contracts_vows"),
                meet=P.pop("meet_work"), hearsay=P.pop("relay_hearsay"), between=P.pop("contracts_between"),
                plans=P.pop("contracts_plans"), plans_mine=P.pop("contracts_plans_mine"),
                goods=goods_stake(P.pop("goods_stall", False), P.pop("goods_purse", False))  # v4-3-literal: the preset's
                if P.pop("goods", False) else None,
                **({"_unread": P} if P else {}))  # a preset key this file doesn't know fails persist.start loudly


SANDBOX_GENESIS = {}


def sandbox_genesis_stakes(seed, agents):
    """The genesis stakes of a world started by `python -m asiimov.live --sandbox --seed SEED --agents N` (a stub
    mind, the server never served), once per seed and size."""
    if (seed, agents) not in SANDBOX_GENESIS:
        from asiimov import live
        seen, serve0 = {}, live.serve

        async def serve(runner, *a, **k):
            seen["stakes"] = json.loads(runner.sim.events[0].to_json())["data"]["population"]["stakes"]
        live.serve = serve
        try:
            live.main(["--out", tempfile.mkdtemp(prefix="sandbox-"), "--no-warm-up", "--agents", str(agents),
                       "--seed", str(seed), "--sandbox", *OFF_FLAGS])
        finally:
            live.serve = serve0
        SANDBOX_GENESIS[(seed, agents)] = seen["stakes"]
    return SANDBOX_GENESIS[(seed, agents)]


def got_living(run):
    return run.sim.events[0].data["population"]["stakes"].get("living") is not None


def world(seed, agents, days, mind_kind, flown):
    S.FLOWN = flown
    if mind_kind == "fake":
        FAKE.get("mod") and FAKE["mod"].CALLS.clear()
    mind = StubMind() if mind_kind == "stub" else hears_cls()() if mind_kind == "hears" else fake_mind()
    TIMES.clear()
    TIME_SAMPLES.clear()
    BARE_SAMPLES.clear()
    watch_prompts(mind)
    if mind_kind == "fake":
        FAKE["mod"].CALLS.clear()
    out = tempfile.mkdtemp(prefix=f"pre70-{seed}-")
    run = persist.start(out, seed, agents, mind, "id", None, 16 if mind_kind == "fake" else 1,
                        mind_kind="llm" if mind_kind == "fake" else "stub", **preset_stakes())
    want = json.loads(json.dumps(sandbox_genesis_stakes(seed, agents)))  # the world `asiimov.live --sandbox` starts,
    assert got_living(run), "run this with --stake living=..."  # target: --sandbox as it ships, plus --living
    got = run.sim.events[0].data["population"]["stakes"]
    assert got == want, f"not the --sandbox world's stakes: {sorted(k for k in set(got) | set(want) if got.get(k) != want.get(k))}"
    sim = run.sim
    DAY = S.TICKS_PER_DAY
    # -- watchers (read only)
    ended = {}
    end = sim._end_step

    def watched_end(a, author, ok, why):
        if author == "deliberate" and a.get("override") and a["override"].get("event") is not None:
            ended.setdefault(a["override"]["event"], (ok, why))
        elif author == "intent" and a.get("intent") and a["intent"]["i"] == 0:
            src = sim.events[a["intent"]["event"]].parents
            if src:
                ended.setdefault(src[0], (ok, why))
        return end(a, author, ok, why)
    sim._end_step = watched_end
    draws = collections.Counter()
    cd = sim._come_draw

    def watched_draw(x, r, tid):
        n_ev, n_dr = len(sim.events), len(x.get("drawn", []))
        res = cd(x, r, tid)
        new = len(x.get("drawn", [])) > n_dr and not (res == "yes" and len(sim.events) == n_ev)
        draws[f"{'new' if new else 'held'}:{res}"] += 1
        return res
    sim._come_draw = watched_draw
    voiced = []
    emit = sim._emit

    def watched_emit(kind, origin, actor, data, parents=(), mind=None):
        if kind == "voiced" and isinstance(data.get("to"), int) and actor is not None:
            ag = sim.state["agents"]
            voiced.append({"apart": bool(data.get("apart")), "near": sim._near(ag[actor], ag[data["to"]]),
                           "reach": sim.reach(ag[actor], ag[data["to"]])})
        return emit(kind, origin, actor, data, parents, mind)
    sim._emit = watched_emit

    ck = Checker(sim)
    bad = []

    def step(acts):
        bad.extend(ck.step(acts))

    while sim.state["tick"] < 43:
        step([])
    ag = sim.state["agents"]
    me = next(a["id"] for a in ag if not a["asleep"] and a["place"] is not None and a["role"] in S.WORKPLACE
              and a["role"] != "child")
    step([{"kind": "possess", "agent": me}])
    held = sim.state["tick"]
    step([{"kind": "act", "action": "go_to", "place": "plaza"}])
    k, lent_day = 0, collections.Counter()
    typed = collections.Counter()
    goods_sent = collections.Counter()

    def goods_act(t, near):
        """economy-1 step 2a: one goods act an hour, by turns, where the body's own holdings and who is in reach allow."""
        g = sim._goods() if hasattr(sim, "_goods") else None
        if not g:
            return None
        items, n = g["items"], t // 6
        stall = sim.state.get("goods_stall")
        if stall and body["place"] == "market":  # step 3a, the player's side: buy at the stall, sell to it, by turns
            has = [x for x in items if stall[x]["stock"] > 0 and body["inv"]["coin"] >= sim._good_price(x)]
            room = [x for x in items if body["inv"][x] > 0 and stall[x]["stock"] < sim._stall_cap(x)[0]]
            turn = goods_sent["stall_turns"]
            goods_sent["stall_turns"] += 1
            if has and (turn % 2 == 0 or not room):
                goods_sent["buy_at_stall"] += 1
                return {"kind": "act", "action": "buy_at_stall", "good": has[(seed + n) % len(has)]}
            if room:
                goods_sent["sell_at_stall"] += 1
                return {"kind": "act", "action": "sell_at_stall", "good": room[(seed + n) % len(room)]}
            return None
        makers = [o for o in near if sim._good_of(o["role"])]
        mine = [x for x in items if body["inv"][x] > 0]
        turn = n % 4
        if turn == 0 and makers and body["inv"]["coin"] > 0:
            goods_sent["buy_good"] += 1
            mk = makers[(seed + n) % len(makers)]
            if "split" in g and goods_sent["buy_good"] % 2 == 0:  # v4, as check-split.py: every other buy names a good
                made = sim._goods_made(mk["role"])
                goods_sent["buy_good_named"] += 1
                return {"kind": "act", "action": "buy_good", "target": mk["id"],
                        "good": made[(seed + goods_sent["buy_good_named"]) % len(made)]}
            return {"kind": "act", "action": "buy_good", "target": mk["id"]}
        if turn == 1 and mine and near:
            goods_sent["gift"] += 1
            return {"kind": "act", "action": "offer", "target": near[(seed + n) % len(near)]["id"],
                    "give": {mine[n % len(mine)]: 1}, "want": {}}
        if turn == 2 and makers:
            o = makers[(seed + n) % len(makers)]
            good = sim._good_of(o["role"])
            if body["inv"]["coin"] >= items[good]["price"]:
                goods_sent["offer_buy"] += 1
                return {"kind": "act", "action": "offer", "target": o["id"], "give": {"coin": items[good]["price"]},
                        "want": {good: 1}}
        if turn == 3 and mine and near:
            good = mine[n % len(mine)]
            goods_sent["offer_sell"] += 1
            return {"kind": "act", "action": "offer", "target": near[(seed + n) % len(near)]["id"],
                    "give": {good: 1}, "want": {"coin": items[good]["price"]}}
        return None
    body = ag[me]

    def stand(t):
        """Where the body keeps itself: the market from 08:00 to 14:00 in a world with a goods stall, else the plaza."""
        return "market" if "goods_stall" in sim.state and 48 <= t % DAY < 84 else "plaza"

    def borrowed(d):
        return any(e.kind == "contract" and not e.data.get("proposed") and e.tick // DAY == d
                   for e in sim.events[-4000:])
    while sim.state["tick"] < days * DAY:
        t, acts = sim.state["tick"], []
        if not body["asleep"] and body["route"] is None and (body.get("override") or {}).get("do") in (None, "roam"):
            owed = sim._owed(me)
            near = [o for o in ag if o["id"] != me and not o["asleep"] and sim.reach(body, o)]
            gact = goods_act(t, near) if t % 6 == 4 else None
            sick = hasattr(sim, "_goods") and sim._goods() and str(me) in sim.state.get("sick", {}).get("ill", {})
            asks = [q["asker"] for q in sim.state["player"].get("asks", []) if any(o["id"] == q["asker"] for o in near)]
            marked = [(o["id"], m["goods"][0]) for o in near
                      for m in [sim.state["player"].get("tapped", {}).get(str(o["id"]))] if m and t < m["until"]]
            if asks:  # typed-acts: an ask that stands is answered in words, yes and no by turns, and every third by
                acts = [{"kind": "act", "action": "say", "target": asks[0],  # the chip, whose words follow (below)
                         "text": "Yes, take it." if typed["answers"] % 3 == 0 else "No, I can't spare any."}]
                if typed["answers"] % 3 == 2:
                    acts = [{"kind": "act", "action": "agree", "target": asks[0]}]
                typed["answers"] += 1
            elif marked:  # typed-acts (Steering 15:24Z): a chip handed them a good; now its words, or another gift's
                to, good = marked[0]
                other = {"food": "coin", "coin": "food"}[good]
                acts = [{"kind": "act", "action": "say", "target": to,
                         "text": f"Here, take 1 {good if typed['taps'] % 2 == 0 else other}"}]
                typed["taps"] += 1
            elif t % 6 == 1 and (t // 6) % 4 == 1 and near and body["inv"]["food"] > 2 and body["inv"]["coin"] > 2:
                acts = [{"kind": "act", "action": ("give_food", "give_coin")[typed["chips"] % 2],  # a chip's gift
                         "target": near[(seed + t) % len(near)]["id"]}]
                typed["chips"] += 1
            elif gact is not None:
                acts = [gact]
            elif t % 6 == 5 and sick and str(me) not in sim.state["sick"].get("dosed", {}) and body["inv"]["remedy"] > 0:
                acts = [{"kind": "act", "action": "take_remedy"}]
                goods_sent["take_remedy"] += 1
            elif owed:  # keep the player's own word: find whom it owes and settle
                rec, i = owed[0]
                to = rec["clauses"][i]["to"]
                what = {x: n for x, n in rec["clauses"][i].get("what", {}).items() if n}  # a meeting hands nothing
                if any(o["id"] == to for o in near):
                    acts = [{"kind": "act", "action": "settle", "target": to}]
                    if set(what) == {"coin"} and what["coin"] <= 9 and typed["pays"] % 2 == 0:
                        acts = [{"kind": "act", "action": "say", "target": to, "text": f"Here, take {what['coin']} coin"}]
                    typed["pays"] += 1
                elif t % 3 == 0 and not ag[to]["asleep"]:
                    acts = [{"kind": "act", "action": "seek", "target": to}]
            elif t % 6 == 0 and body["place"] != stand(t):
                acts = [{"kind": "act", "action": "go_to", "place": stand(t)}]
            elif t % 6 == 0 and near and lent_day[t // DAY] < 3 and t % DAY >= 48 and not borrowed(t // DAY) \
                    and body["inv"]["coin"] >= sim._price() + 2 and (t // 6) % 2 == 0:
                free = [o for o in near if not sim._between(me, o["id"]) and o["inv"]["food"] > 0]
                if free:  # up to three tries a day, until one lends
                    o = free[(seed + t + lent_day[t // DAY]) % len(free)]
                    acts = [{"kind": "act", "action": "offer", "target": o["id"], "give": {}, "want": {"food": 1},
                             "later": {"give": {"coin": sim._price() + 2}, "want": {}, "due": slot(t, DAY)}}]
                    lent_day[t // DAY] += 1
            elif t % 6 == 0 and near:
                o = near[k % len(near)]
                others = [x for x in ag if x["id"] not in (me, o["id"]) and x["role"] != "child"]
                text = (FOOD_ASK, f"Tell {others[(k * 7 + seed) % len(others)]['name']} to come find me.",
                        "Here, take 1 food", "Here, take 2 coin", "Can I buy some food from you?",
                        "Can I buy some food? Here, have some coin.")[k % 6]  # typed-acts and buy-words: by turns of six
                if PAID and k % 6 in (2, 3):  # the paid set: no plain gifts, so the body keeps coin to buy with
                    text = "Can I buy some food? Here, have some coin."
                acts, k = [{"kind": "act", "action": "say", "target": o["id"], "text": text}], k + 1
            elif t % 6 == 0:
                acts = [{"kind": "act", "action": "wait"}]
            if t % 6 in (1, 2, 3) and not any(a["action"] in ("seek", "go_to") for a in acts):  # v4: it walks (stride)
                x0, y0, x1, y1 = bounds(sim.map)
                home = list(sim.map["places"][stand(t)]["anchor"])
                h = int(hashlib.sha256(f"{seed}:{t}".encode()).hexdigest(), 16)
                tile = [min(max(home[0] + h % 11 - 5, x0), x1), min(max(home[1] + (h // 11) % 11 - 5, y0), y1)]
                for j, f in enumerate((200, 400)):
                    to = home if t % 6 == 3 and j == 1 else tile
                    acts.append({"kind": "act", "action": "walk", "to": to, "f": f, "w": t * 10_000 + f * 10_000 // 600})
        step(acts)
    sim.finish()
    ev = sim.events
    for e in ev:  # buy-words: what the readings found and what the sales did, read from the log
        if e.kind == "decided" and e.data.get("move") == "wants_to_buy_food" and e.data.get("typed"):
            goods_sent[f"buy:rolled:{e.data['answer']}"] += 1
        elif e.kind == "mind_answer" and "buy" in (e.data.get("typed") or {}):
            try:
                read = json.loads(e.mind["raw_output"]).get("buys")
            except (ValueError, AttributeError):
                read = None
            goods_sent[f"buy:read:{read}"] += 1
            if read == "yes":
                d = e.data["deal"]
                goods_sent["buy:answer:" + (d.get("withheld") or e.data["offered"][0])] += 1
        elif e.kind == "deal" and e.data.get("typed") and e.data["move"] == "wants_to_buy_food":
            goods_sent["buy:deal:" + ("sold" if e.data["ok"] else e.data["why"])] += 1
            goods_sent["buy:paid"] += 1 if e.data.get("paid") else 0
        elif e.kind == "receipt" and e.data.get("action") == "give_coin" and e.origin == "rule" and e.parents \
                and ev[e.parents[0]].kind in ("mind_answer", "deal") and len(e.parents) > 1:
            goods_sent["buy:back:" + (e.data.get("why") or "")] += 1
    for e in ev:  # typed-acts: what the readings sent, from the log
        if e.kind == "receipt" and e.parents and ev[e.parents[0]].kind in ("mind_yesno", "mind_hands"):
            goods_sent[f"typed:{e.data['action']}:{e.data['why']}"] += 1
    for kind in ("mind_yesno", "mind_hands"):
        goods_sent[f"typed:{kind}"] = sum(1 for e in ev if e.kind == kind)
    for e in ev:  # Steering 15:24Z: the words said after a chip's gift, and whether a reading of them sent anything
        if e.kind == "mind_hands" and "tapped" in e.data:
            sent = any(x.kind == "receipt" and x.parents and x.parents[0] == e.id for x in ev[e.id + 1:e.id + 40])
            goods_sent[f"typed:tapped:{'sent' if sent else 'nothing'}"] += 1
    goods_sent["typed:converse_skipped"] = ck.taps.skipped  # Steering 15:24Z point 2: counted, named if not 0
    # -- replay
    t0 = time.time()
    try:
        replay(list(ev))
        rep = "identical"
    except Exception as e:  # a divergence is a finding
        rep = f"{type(e).__name__}: {str(e)[:200]}"
    # -- errors (L53)
    errs = collections.Counter()
    samples = {}
    for e in ev:
        found = []
        errors(e.data, "data", found)
        if e.mind:
            errors(e.mind, "mind", found)
        for p, msg in found:
            errs[e.kind] += 1
            samples.setdefault(e.kind, msg)
    # -- deliberations (L7)
    first = {}
    for e in ev:
        if e.kind == "receipt" and e.parents and ev[e.parents[0]].kind == "mind_deliberate" and e.parents[0] not in first:
            first[e.parents[0]] = e
    rows = []
    for e in ev:
        if e.kind != "mind_deliberate" or e.actor == me or e.data.get("filed", e.tick) <= held:
            continue
        r = first.get(e.id)
        ok, why = (bool(r.data.get("ok")), r.data.get("why")) if r else (None, "no act")
        if ok and e.id in ended:
            eok, ewhy = ended[e.id]
            ok, why = (False, "missed: " + ewhy) if not eok or (r.data.get("action") == "seek" and ewhy != "met") \
                else (True, ewhy)
        rows.append({"flew": "filed" in e.data, "ok": ok, "why": why})
    acted = [r for r in rows if r["ok"] is not None]
    fails = [r for r in acted if not r["ok"]]
    # -- promises
    made = [e for e in ev if e.kind == "contract"]
    vows = {e.id for e in made if e.data.get("vow") is not None}
    t1 = {e.id for e in made if e.data.get("proposed") and e.id not in vows}
    loans = {e.id for e in made if not e.data.get("proposed")}
    c = collections.Counter()
    t1_breaches = []
    for e in ev:
        if e.kind in ("kept", "breach", "mended") and e.data.get("contract") in vows:
            c[f"vow_{e.kind}" + (f"_{e.data.get('why')}" if e.kind == "breach" else "")] += 1
            if e.kind == "breach" and e.actor != me:
                c["vow_mend_meant"] += e.data.get("mend", 0)
            continue
        if e.kind == "mind_vow":
            c["vow_read"] += 1
            c["vow_read_yes"] += '"come": "yes"' in (e.mind or {}).get("raw_output", "").replace('":"', '": "')
            continue
        if e.kind == "reply" and e.data.get("with") == me and COME_LINE in str(e.data.get("says", "")):
            c["come_line_said"] += 1
        if e.kind == "kept":
            c["t1_kept" if e.data["contract"] in t1 else "loan_kept" if e.actor == me else "other_kept"] += 1
        elif e.kind == "breach":
            key = "t1_broken_" if e.data["contract"] in t1 else "loan_broken_" if e.actor == me else "other_broken_"
            c[key + e.data["why"]] += 1
            if e.actor != me:
                c["mend_meant"] += e.data.get("mend", 0)
            if e.data["contract"] in t1:
                t1_breaches.append({"tick": e.tick, "by": e.actor, "why": e.data["why"], "mend": e.data.get("mend", 0),
                                    "contract": e.data["contract"], "due": next(
                                        cl["due"] for x in made if x.id == e.data["contract"]
                                        for cl in x.data["clauses"])})
        elif e.kind == "weighed" and e.data.get("contract") in t1:
            c["t1_weighed"] += 1
            c["t1_weighed_keeps"] += e.data["keeps"]
            c["t1_weighed_limit_sum"] += e.data["limit"]
        elif e.kind == "mended":
            c["mended_by_villager" if e.actor != me else "mended_by_player"] += 1
        elif e.kind == "decided" and e.data.get("later"):
            c["loan_decided_" + e.data["answer"]] += 1
        elif e.kind == "unpromised":
            c["unpromised_" + e.data["why"]] += 1
        elif e.kind == "mind_answer" and isinstance(e.data.get("typed"), dict):
            c["typed_answers"] += 1
            c["t1_listed"] += "promise" in e.data["typed"]
        elif e.kind == "receipt" and e.actor == me and e.data.get("action") in ("offer", "settle"):
            c[f"{e.data['action']}_{'ok' if e.data['ok'] else 'refused:' + str(e.data.get('why'))}"] += 1
        elif e.kind in ("tell", "told", "come", "came", "come_lapsed", "give", "voiced"):
            if e.kind == "tell" and e.data.get("ask"):
                c["tell_with_come"] += 1
            elif e.kind != "tell":
                c[e.kind] += 1
    open_ = sim.state.get("contracts", {}).get("open", [])
    return {
        "goods_sent": dict(goods_sent),
        "walks": walk_counts(ev),
        "seed": seed, "mind": mind_kind, "arm": "fly" if "deliberate" in flown else "block", "body": me,
        "ticks": sim.state["tick"], "events": len(ev), "lines_said": k,
        "errors": dict(errs), "error_samples": samples, "invariant_breaches": len(bad), "breach_samples": bad[:5],
        "replay": rep,
        "come_draws": dict(draws), "came": c["came"], "come_lapsed": c["come_lapsed"], "come_yes_events": c["come"],
        "tell_with_come": c["tell_with_come"],
        "t1_made": len(t1), "t1_listed": c["t1_listed"], "typed_answers": c["typed_answers"],
        "t1_kept": c["t1_kept"], "t1_broken": {k[10:]: v for k, v in c.items() if k.startswith("t1_broken_")},
        "t1_breaches": t1_breaches, "t1_weighed": c["t1_weighed"], "t1_weighed_keeps": c["t1_weighed_keeps"],
        "t1_weighed_limit_sum": c["t1_weighed_limit_sum"], "t1_open_end": sum(1 for r in open_ if r["id"] in t1),
        "unpromised": {k[11:]: v for k, v in c.items() if k.startswith("unpromised_")},
        "loans_made": len(loans), "loan_decided": {k[13:]: v for k, v in c.items() if k.startswith("loan_decided_")}, "loan_kept": c["loan_kept"],
        "loan_broken": {k[12:]: v for k, v in c.items() if k.startswith("loan_broken_")},
        "player_receipts": {k: v for k, v in c.items() if k.startswith(("offer_", "settle_"))},
        "other_broken": {k[13:]: v for k, v in c.items() if k.startswith("other_broken_")},
        "mend_meant": c["mend_meant"], "mended_by_villager": c["mended_by_villager"],
        "mended_by_player": c["mended_by_player"],
        "voiced": len(voiced), "voiced_apart": sum(v["apart"] for v in voiced),
        "voiced_unmarked_not_near": sum(1 for v in voiced if not v["apart"] and not v["near"]),
        "voiced_marked_but_near": sum(1 for v in voiced if v["apart"] and v["near"]),
        "voiced_out_of_reach": sum(1 for v in voiced if not v["reach"]),
        "deliberations": len(rows), "flew": sum(r["flew"] for r in rows), "acted": len(acted), "failed": len(fails),
        "fail_by_why": dict(collections.Counter(r["why"] for r in fails)),
        "vow_read": c["vow_read"], "vow_read_yes": c["vow_read_yes"], "come_line_said_to_body": c["come_line_said"],
        "vow_made": len(vows), "vow_kept": c["vow_kept"],
        "vow_broken": {k[11:]: v for k, v in c.items() if k.startswith("vow_breach_")},
        "vow_mend_meant": c["vow_mend_meant"], "vow_mended": c["vow_mended"],
        "vow_open_end": sum(1 for r in open_ if r["id"] in vows),
        "times": dict(TIMES), "time_samples": list(TIME_SAMPLES), "bare_samples": list(BARE_SAMPLES),
        "replay_s": round(time.time() - t0, 1),
        **({"fake_calls": dict(collections.Counter(x["kind"] for x in FAKE["mod"].CALLS)),
            "fake_priority": dict(collections.Counter(f"{x['kind']}:{x['priority']}" for x in FAKE["mod"].CALLS)),
            "fake_temperature": dict(collections.Counter(f"{x['kind']}:{x['temperature']}" for x in FAKE["mod"].CALLS)),
            "mind_calls": dict(collections.Counter(x.get("kind") for x in getattr(mind, "calls", [])))}
           if mind_kind == "fake" else {}),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6])
    ap.add_argument("--agents", type=int, default=100)
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--minds", nargs="+", default=["hears", "stub"])
    ap.add_argument("--arms", nargs="+", default=["fly", "block"])
    ap.add_argument("--out")
    a = ap.parse_args()
    load(a.checkout)
    built = S.FLOWN
    assert "deliberate" in built, "run this on engine 65 or later"
    res = {"engine": S.ENGINE_VERSION, "agents": a.agents, "days": a.days, "seeds": a.seeds, "worlds": []}
    for s in a.seeds:
        for m in a.minds:
            for arm in a.arms:
                t0 = time.time()
                w = world(s, a.agents, a.days, m, built if arm == "fly" else ("plan", "reflect"))
                w["wall_s"] = round(time.time() - t0, 1)
                res["worlds"].append(w)
                print(json.dumps(w), flush=True)
                if a.out:
                    json.dump(res, open(a.out, "w"), indent=1)
    S.FLOWN = built


if __name__ == "__main__":
    sys.exit(main())
