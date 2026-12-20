#!/usr/bin/env python3
"""Check 1, modern: every line an Engine 157 prompt says, read against the world's own log and state.

Check 1 is the prompt-vs-ledger check: a prompt may say only what the log (and the world's state at the prompt's
tick) holds. Its sealed tool (docs/handoff/check1-kit/results/tools/c1-ledger/, last read green at Engine 127) no
longer runs on this engine: its `Interpret._interp_file` wrapper takes the 7 arguments of Engine 127, so Engine 134's
`tapped` and Engine 146's `record_said` (sim_interpret.py:161, sim_typed.py:403) make a line's interpret filing a
TypeError that ends the world; its runner probes flags in asiimov/live.py that moved to asiimov/world.py; and
engines 128 to 156 added lines no rule of its reads. This tool runs the sealed tool's
rules unchanged (it imports them, read-only and hash-pinned; the kit is never written) and adds what the engine says
now, so a contradiction is caught and nothing true is reported.

How it reads a prompt ("read, then peel"): every rule of Engine 155 and 156 reads its own line against the ledger and
then takes it out, so the sealed rules see the shapes they know (as the sealed tool's own `days_back` does for
remembered days). Each new rule is a method of `Modern` named for the line it reads, and each class it reports is
listed in RULES below; E157's lines go in the same way: a rule, its peel, its plants (ModernMutator), and its shapes
in OWNERS (a new line shows first as unknown/now, until a rule and an entry take it).

  F3a  aims/since       "# What I mean to do"'s "- NAME: WORDS (set WHEN); since then: ..." and a turn's "Why it is
                        your turn: about NAME, you meant to: ... (set WHEN); since then: ...", against what changed
                        hands between the two after the `life` event that set the aim, in the log
  F4   between/*        "Today between you: ...; nothing else changed hands." (or Yesterday) in an answer, an
                        offer's tail and a turn's ledger line, against the pair's transfers on the later of today and
                        yesterday that saw any; and its absence where the log has some (answers and turns only)
  F5   makers/*         " Makers: farmers (you, X and 1 more), ...": each trade that makes a village good and the
                        villagers of that trade in the world's state ("you" for the holder, then affinity, then id),
                        two a trade and the count of the rest
       tithe/*          " At midnight the village chest takes R in 100 of the coin you hold over F.": the world's
                        tithe stake, never to a child or an elder, and missing nowhere it is owed
  F6   heard/*          " You heard this already, from X WHEN.": X passed this claim to the listener at a time WHEN
                        names, other than in this telling: aloud before the line answered, or in a talk or told that
                        gave the listener the claim by the answer's time (not the voiced line's own telling, its
                        parents[1]); and never missing where an aloud pass came before. The same-tick tie (two
                        tellers at one time, A5) is counted, not failed: both are true, and the engine names the held
                        claim's teller (R9: fewer hops, then fresher; first kept at a tie), else the first aloud pass
       here/*           "Here with you: P+ and N other(s)." (a turn's head, HERE_SAID) and the situation's
                        "Here: P+ and N others." / "Here: N people.", against who was at the place at the tick
  E155 notes and tails  the note shapes engines 128 to 156 added (a visit or a talk at a home or in the open, a tool
                        worn out, a dose and its sickness's status as each of those near have it, a remedy handed
                        over, the teller's role in a pass note), read by rules of the sealed kind (note/*); Engine
                        155's "That visit or promise with X holds nothing (WHY)" said to the sealed two-way rule as
                        it knows it (tw/*); "You answer X now." (feel/*); the kin form of "About X" (feel/*); the
                        gate's "Nothing changes hands in this talk." where the line answered was said more than
                        once, each time read as plain talk (feel/gate_missing); the Day-1 reasons of a turn, sick kin
                        and a good lacking for work (life/*)
  sealed, tightened     where the sealed tool's own self-test showed a changed line read as true: "about S, whom
                        I've never met" (a note, a told line) names the claim's doer and is there wherever that one
                        was never met (note/*, claim/*: the sealed rules held S only to never met); a gift note's
                        thing handed is its own receipt (note/*: the sealed one took a good's sale for a gift)
       state/*          the Now's state facts against the world's state at the prompt's tick (as the sealed v4-5
                        reads hunger): where the holder is, its hunger, what it carries, the food price, the
                        market's stock and prices, the village goods' prices, its family, the sickness of the
                        holder, its family and those it heard of, a decide call's two facts of the speaker; each
                        "People I know" line's affinity, the holder's record of that one (the sealed rule reads the
                        line's tag and note, never its number); and the two sections the sealed tool never read,
                        "# Today's plan" (the plan's blocks) and "# My intentions" (the intent's steps)
       choose/*         the goods choose call (never read by the sealed tool): holdings, price, makers, families, and
                        who of the family is sick at home with no remedy in the house
       unknown/*        the census: every head, Now sentence and How-you-act line by shape against OWNERS, which
                        names what reads each kind of line ("say" for instructions, "unread" for facts no rule
                        reads); a line of a kind Engine 157 does not say is unknown/<where>
  F7   compact/*        "# Today"'s "HH:MM–HH:MM talked with N at P (K times)" (memory._compact_talks, with or without
                        its day lead): K talks of the holder's with N whose note says P, one after another among its
                        talks of that day (no talk of other words between), the first at HH:MM and the last at HH:MM;
                        then said to the sealed rules as its first note ("HH:MM talked with N at P"), which it is
  F8a  season/*         the economy line's "Season: day D of N in the year; ...": the day of the year, the harvest and
                        the winter after it (or the winter days left), and a working adult's share of the household's
                        winter meals (3 a day for itself and its share of the family's children and elders), from the
                        year in genesis and the family; and its absence where an Engine 157 economy line owes it
  K3   commission/*     "At the market you get C coin for each meal sold while you are at work there; there is no
                        wage.": said to a trader only, in a world with the market stake, at its commission; never a
                        wage sentence to a trader there
  K2   kept/*           "# What I believe"'s "- kept:X: N kept their word to V (heard from Y | people say)": a claim of
                        a `kept` of X's that the holder took from Y (or as hearsay), its victim as the claim has it at
                        that hop, never beside a breach of X's to the holder that stands
       lifetime/*       "# How I feel"'s "Lifetime from A to B — gifts G, loans L, promises broken K, made good M."
                        (living persistence, own_acts.OwnActs.history): each direction's counts in the log, about the
                        one its block is about, and there wherever the pair has any; then taken out for the sealed
                        rule, which knows no such line
       keep/*           a turn's "- keep: yes if you will keep the promise this turn is about ..." field (and "keep"
                        in its reply's shape): in a turn the log's trigger files about a promise of the holder's own,
                        and in no other prompt
       here/fact        an answer's " N is here." (sim_claims.HERE_FACT): N is at the place and the holder has never
                        met them in person
  F3b  trade/*          a wanting turn's aim_on trade sides ("selling N GOODS", "buying GOODS from N"): each a trade
                        open with a villager awake at the holder's place as the state stands (to sell, the holder holds
                        one and N's trade uses it; to buy, N's trade makes it and the holder's uses it), by N's id, the
                        goods in the table's order, selling first, six at most, after the ledger's sides; the aim_on
                        line's trade tail (the trade-only line where nothing else is offered) with them and nowhere
                        else; then taken out for the sealed aim_on rule. Its note, "I sold N W; I no longer mean to:
                        ..." ("I gave N W", "I bought W from N", "N gave me W"), is the intention's settled end and the
                        transfer it cites (note/trade_*)
       feel/days_ago    living persistence's "(N days ago)" on a feel cause: two days back or more, then said as
                        "(on Day D)" for the sealed rule, which reads it against the cause's time
       life/want_*      proactive living's reason "you last spoke with N at least a day ago": the trigger the log
                        filed is a reconnect about N, citing their latest direct line, which is a day old or more
       feel/history     living persistence's four causes on a feel line (the sealed rule reads two): each older one
                        read as the sealed rule reads a cause, against the log's; then taken out for the sealed rule
  E2B  notes, claims    a held body's civic acts and their news (note/*): "gave N coin to the village chest" (food:
                        the store), "sold N food at the market for C coin", "worked WHERE for B: N food" and B's "A
                        worked WHERE for me" (B there and awake as it was made, or handed its food after); K1's "ate
                        from the village granary" and "got 1 food from the village granary"; each against its event.
                        The claims of those who saw the gift or got the work (claim/*: "P gave X to the village in
                        front of W", "P worked WHERE for W"), W the holder at hop 0 and at hop 1 the one who told it;
                        who was beside whom as each act landed is the world's, which Hooks records then
  G-a  feel/gate_*      the gate's "Nothing changes hands in this talk." (Sim._request's answer tail) in a unified world
                        (genesis talk `acts` and `sayback`, as --core-v2), whose lines are read by `mind_interpret` (and
                        `mind_yesno` while an ask stands) where the sealed gate knows only `mind_hands`: each line's
                        reading as Typed._plain_line takes it, the listener's latest before the prompt (chat, tells,
                        answers or a price inquiry; a yesno read neither), is said to the sealed rule as plain talk or
                        as none (feel/gate_unread, feel/gate_missing); where a branch the answer tail takes before the
                        plain one answers the line (an asked visit, a delivery, a dialogue deal, a talk move, a typed
                        gift: feel/gate_before_*), the sentence is none of its words (feel/gate_unread); and a reply
                        that may settle what is owed now (declare's `settle`) is told no such sentence
                        (feel/gate_settle)
  G-b  feel/gate_*      where the listener's occasion holds what the engine couldn't hold (a line that held nothing, a
                        delivery it couldn't promise, an ask to settle), the sentence is owed whatever the line was read
                        as (feel/gate_missing), and the rest of the tail is the sealed gate's ledger; the occasion is
                        the one Sim._request builds the prompt from (Hooks holds its view and parents while the request
                        is made: Sim._maybe_deliberate has taken the listener's own by then)
  G-c  unheld_note/*    the note such an answer says before it: the one its occasion's reason names
                        (sim_twoway.UNHELD_ANSWER; sim.BRING_UNHELD for a delivery), and no note where the occasion
                        holds none; the census owns each of their sentences from the engine's own words (engine_rows),
                        so they can't drift
       typed_paid/*     a typed payment's line (sim_typed.gift_said: "X paid you P just now, toward the O they owe you;
                        they still owe you S.", the whole, last and tapped forms, and "The other E is a gift."): the
                        latest payment X made the holder, what it paid, toward which promise's goods, what is still owed
       promise_refusal/* "You can't agree to this, as R." / "You can't agree to this now." and "Tell them no."
                        (Contracts._promise_choice, contracts.py:747): said to an offer with a promise in it where, and
                        only where, the world withholds it at the prompt (Sim._request: Deals._offer_limit, then
                        Contracts._later_limit), R that reason's words (LATER_WHY, OFFER_WHY)
  E158 note/hearth_*    the winter hearth's notes (Engine 158 F-C): "lit the hearth" (the household's own wood, by the
                        night's rule or a held body's light_hearth), "lit the hearth with wood from the village shelf",
                        "the hearth was cold tonight" and "took a remedy from the village shelf"; each against its
                        event (note/hearth_* plants turn one into another)
  known/*             a genuine Engine 156 fault this tool found (KNOWN), counted apart from the bad total; Engine 158
                        fixed both, so from it on each is the fault its class has (now/clock, state/place)

Sets (run with --set; the sealed runner's three small sets, on the kit's v5 world scripts, which probe the launcher's
flags through --help instead of grepping asiimov/live.py; capability probes read the engine's own modules):

  paid      check-sandbox-v4-7d-v5.py, living {"who": 0, "triggers": "both"}: small36 (seeds 3-6, fake, fly and
            block) and mutate34 (seeds 3 4, fake, fly, --mutate 3)
  wants     check-sandbox-v4-7c-v5.py, living {"who": 0, "triggers": "wants"}: small34 (seeds 3 4, stub hears fake,
            fly and block) and mutate34 (seeds 3 4, stub fake, fly, --mutate 3); only where sim_living has "wants"
  aimcomes  check-sandbox-v4-7c-comes-v5.py, living {"who": 0, "triggers": "wants", "aim_on": true}: the same jobs;
            only where sim_living has aim_comes' row

Usage (from the repo root; $0, StubMind and the kit's local fake model only):
    python -I scripts/check1_ledger.py --set all --out runs/check1 [--jobs 6] [--json]
    python -I scripts/check1_ledger.py --set paid --job small36 --seeds 3 --minds fake --arms fly --json
    python -I scripts/check1_ledger.py --log runs/demo/events.jsonl --json      # an existing world, by replay
    python -I scripts/check1_ledger.py --log runs/demo/events.jsonl --mutate 1  # and its self-test, every prompt

Bar: every class 0 (contradictions, unparsed and unknown), every replay identical, 0 invariant breaches, 0 errors,
and in a self-test (--mutate) every planted contradiction caught.
"""
import argparse
import bisect
import collections
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "docs", "handoff", "check1-kit")
PLAY = "research/economy1/play"
BASE_TOOL = "results/tools/c1-ledger/c1_ledger-v4-12-apart-aimon-comes-refgift-today.py"
# The kit's files this tool reads, by sha256 (KIT-SHA256SUMS): the sealed tool whose rules it runs, the v5 world
# scripts of its three sets and the fake model they serve. A kit that differs is not the one these rules were
# written against.
PINS = {
    BASE_TOOL: "f3afef7c9b0bc10370f0ae91e3d1170334e96befa21fa364baaaf451edde96be",
    f"{PLAY}/check-sandbox-v4-7d-v5.py": "0ab64723a2eb5f48b36f218d8216ededc03bda94e5bc8782d76bd690622fbdcb",
    f"{PLAY}/check-sandbox-v4-7c-v5.py": "8c1776d72b0ebf480d8006f1cc6cfed47faf3cffec66d14c12fc5750e5908e03",
    f"{PLAY}/check-sandbox-v4-7c-comes-v5.py": "68ee25a09b0328a417a64dac86465ebeaade03b5809c96e8d68a1aa81d2e9edb",
    f"{PLAY}/fake_model.py": "e2a5960424a184a681d134ef778f6eea49cb8f19646f1089f89d624301e5000d",
}
SMALL = {"agents": 25, "days": 6}
SETS = {
    "paid": {"world": f"{PLAY}/check-sandbox-v4-7d-v5.py", "living": {"who": 0, "triggers": "both"},
             "jobs": {"small36": {"seeds": [3, 4, 5, 6], "minds": ["fake"], "arms": ["fly", "block"], "mutate": 0},
                      "mutate34": {"seeds": [3, 4], "minds": ["fake"], "arms": ["fly"], "mutate": 3}}},
    "wants": {"world": f"{PLAY}/check-sandbox-v4-7c-v5.py", "living": {"who": 0, "triggers": "wants"},
              "needs": "wants",
              "jobs": {"small34": {"seeds": [3, 4], "minds": ["stub", "hears", "fake"], "arms": ["fly", "block"],
                                   "mutate": 0},
                       "mutate34": {"seeds": [3, 4], "minds": ["stub", "fake"], "arms": ["fly"], "mutate": 3}}},
    "aimcomes": {"world": f"{PLAY}/check-sandbox-v4-7c-comes-v5.py",
                 "living": {"who": 0, "triggers": "wants", "aim_on": True}, "needs": "aim_comes",
                 "jobs": {"small34": {"seeds": [3, 4], "minds": ["stub", "hears", "fake"], "arms": ["fly", "block"],
                                      "mutate": 0},
                          "mutate34": {"seeds": [3, 4], "minds": ["stub", "fake"], "arms": ["fly"], "mutate": 3}}},
}
SAMPLES = 6
TPD = 144
# This tool's own plants (ModernMutator), each a contradiction by construction: a self-test passes only where
# every one is caught. The sealed tool's plants run too and are reported with their catch rate: some of theirs
# can change a line into another true one (a talk an hour earlier that also happened), as they always could.
PLANTS = ("since/", "between/", "makers/", "tithe/", "heard/", "here/", "choose/", "state/", "compact/", "season/",
          "commission/", "kept/", "lifetime/", "keep/", "trade/", "note/trade_", "feel/days_ago", "feel/history",
          "life/reconnect", "note/civic_", "claim/civic_", "feel/gate_unified", "feel/gate_unheld", "feel/gate_settle",
          "unheld_note/", "typed_paid/", "promise_refusal/", "note/hearth_")
HANDED_SHOWN, HERE_SHOWN, MAKERS_SHOWN = 2, 12, 2  # Engine 156's caps (sim_living, sim_economy), as said
SEASON_FROM = 157  # the engine that says the season (F8a, sim_economy.SEASON_LINE): an older log owes no such sentence
KEEP_FIELD = "- keep: yes if you will keep the promise this turn is about, no if you will not."  # sim_living.how
# F3b's words (sim_living.aim_on_line, TRADE_TAIL, TRADE_SIDES): the aim_on line where only trades are offered, the
# tail any line has with a trade, and the most trades a turn offers
TRADE_LINE = "- aim_on: if that aim is about a trade with them listed here, which one it is about; else none."
TRADE_TAIL = " Once that good has changed hands between you that way, an aim about a trade ends."
TRADE_SIDES = 6
HISTORY_CAUSES = 4  # sim_living.HISTORY_CAUSES: the causes a feel block's Why line names with living persistence
# Genuine prompt-vs-ledger faults this tool found on Engine 156, counted under `known/<id>` (not in a set's bad
# total, so a fix shows as the class reaching 0, and anything new still fails): the audit report has each one.
# Engine 158 fixed both (sim_choose.CHOOSE_CLOCK, sim_talk.DECIDE_WHERE): in a log of KNOWN_UNTIL's engine or older
# each is known, and in a later one it is the fault its class has (now/clock, state/place).
KNOWN_UNTIL = 157
KNOWN = {
    "choose_clock": "sim_choose.py:96 (Choose._choose_situation) heads the goods choose call 'Day {tick // "
                    "TICKS_PER_DAY}, {hour}:00.': the day counted from 0 and the minutes dropped ('Day 0, 03:00.' at "
                    "Day 1, 03:10), where every other prompt's clock says 'Day 1, 03:10.'",
    "decide_at_none": "sim_talk.py:663 (Talk._decide_prompt) says 'You are at {t['place']}.' with the raw place, so a "
                      "villager out in the open or on its way is told 'You are at None.', where _situation says 'You "
                      "are out in the open, between places.' or 'You are on your way to the X.'",
}


def clock(t):
    m = (t % TPD) * 10
    return f"{m // 60:02d}:{m % 60:02d}"


def when_words(t, now):
    """sim_living.when_words (not relative): "today at 09:40", "yesterday", "on Day 3"."""
    d, nd = t // TPD, now // TPD
    return f"today at {clock(t)}" if d == nd else "yesterday" if d == nd - 1 else f"on Day {d + 1}"


def heard_when(t, now):
    """sim_voice.heard_when: "at 17:30" today, "yesterday", "on Day 3"."""
    d = now // TPD - t // TPD
    return f"at {clock(t)}" if d == 0 else "yesterday" if d == 1 else f"on Day {t // TPD + 1}"


def cut_out(text, a, b):
    """`text` without text[a:b] and one space beside it (a sentence taken out of its line)."""
    if a > 0 and text[a - 1] == " ":
        a -= 1
    elif b < len(text) and text[b] == " ":
        b += 1
    return text[:a] + text[b:]


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def kit_file(rel):
    """A kit file this tool reads, after its pin: the kit is sealed, so a file that differs is refused."""
    path = os.path.join(KIT, rel)
    got = sha256(path)
    if got != PINS[rel]:
        raise SystemExit(f"{rel}: sha256 {got[:8]}, but this tool reads {PINS[rel][:8]} (the sealed kit)")
    return path


def load_kit_module(rel, name):
    """Import a kit file without writing to the kit (no __pycache__ beside it)."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, kit_file(rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def capable(needs, checkout):
    """Whether the checkout has what a set needs, read from the engine itself (the sealed runner grepped
    asiimov/live.py for flags that now live in asiimov/world.py, so `aimon`, `cause` and `days` read as missing)."""
    if not needs:
        return True
    sys.path.insert(0, checkout)
    from asiimov import sim_living as LV
    if needs == "wants":
        return "wants" in LV.TRIGGERS
    if needs == "aim_comes":
        return hasattr(LV, "LIVING_AIM_COMES") and bool(getattr(LV, "LIVING_AIM_COMES"))
    raise ValueError(needs)


# --------------------------------------------------------------------------------------------------- the rules
# Every class this tool adds, with what it holds a line to. `results()` reports each with its lines read.
RULES = {
    "since": "an aim's 'since then' (F3a) names the transfers between the two after the aim's life event",
    "between": "a pair's 'Today/Yesterday between you' (F4) names their transfers on the later of the two days",
    "makers": "the Makers line (F5) names each making trade's villagers as the state holds them",
    "tithe": "the tithe sentence (F5) is the world's tithe stake, said to every payer and nobody else",
    "heard": "'You heard this already, from X WHEN' (F6) names an earlier pass of the claim to the listener",
    "here": "who is here (HERE_SAID; the situation's Here:) counts everyone at the place at the tick, and an answer's "
            "'N is here.' (HERE_FACT) names one there whom the holder never met",
    "choose": "the goods choose call's facts (holdings, price, makers, family holdings, the sick at home) are the "
              "state's",
    "state": "the Now section's state facts (place, hunger, carry, prices, market, family, sickness), People I know's "
             "affinities, Today's plan and My intentions are the world's",
    "compact": "a compacted talk row (F7) is K talks with N whose note says P, in a row among the day's talks, from "
               "the first time to the last",
    "season": "the season's sentence (F8a) is the year's day, harvest and winter, and the share of the winter's meals",
    "commission": "the market commission (K3) is said to traders alone, at the stake's coin a meal, and no wage to "
                  "them",
    "kept": "a heard kept word (K2) is a kept claim the holder took from its teller, never beside a standing breach",
    "lifetime": "a feel block's lifetime counts (persistence) are the pair's gifts, loans, breaches and mends in the "
                "log",
    "keep": "a turn offers the keep field where, and only where, it is about a promise",
    "trade": "a wanting turn's trade sides (F3b) are the trades open with each villager awake at its place, in order "
             "and six at most, with the aim_on line's trade tail",
    "unheld_note": "the note before the gate's sentence where the engine couldn't hold what a line asked is the one "
                   "its occasion's reason names (UNHELD_ANSWER, BRING_UNHELD), and there is none where it holds none",
    "typed_paid": "a payment line (gift_said) names what the speaker's latest payment to the holder paid, toward "
                  "which promise's goods, and what is still owed of them",
    "promise_refusal": "an offer with a promise in it is refused, for the reason's words, where and only where the "
                       "world withholds it at the prompt",
    "known": "a genuine fault this tool found, by its KNOWN id (counted apart from the bad total)",
    "unknown": "a sentence of '# Now', a '# How you act' line, a schema line or a head no rule reads",
}


# Every kind of line Engine 157 says in a prompt, by the shape the sealed census gives it (names N, numbers 9, goods
# X, people P+, quotes Q), and what reads it: a rule of this tool or the sealed one (by its class), "say" for the
# engine's own instructions (how to answer, a schema: no fact of the world in them), or "unread" for a fact neither
# tool reads (the audit lists them as scope). A census shape no entry owns is `unknown/<where>`: a line this engine
# did not say, and the place a later engine's line shows first, until a rule (or "say") and an entry here take it.
_PAID_ITEM = r"9 (?:X\+?|wood|hoes?|axes?|remed(?:y|ies))(?:(?:, | and )9 (?:X\+?|wood|hoes?|axes?|remed(?:y|ies)))*"
OWNERS = [
    # heads: each section's reader
    ("head", r"# Now \([a-z]+\)$", "now"),
    ("head", r"# (?:Today|Earlier)$", "note"),
    ("head", r"# Core memories$", "core"),
    ("head", r"# What I've been told$", "told"),
    ("head", r"# What I believe$", "belief"),
    ("head", r"# People I know$", "relnote"),
    ("head", r"# My promises$", "promise"),
    ("head", r"# What I am waiting for$", "waiting"),
    ("head", r"# What I mean to do$", "aims"),
    ("head", r"# How you act$", "fields"),
    ("head", r"# How I feel$", "feel"),
    ("head", r"# Lately with N$", "lately"),
    ("head", r"# N$|# How you tend to act$", "say"),  # the soul: genesis's traits and values, in fixed words
    ("head", r"# Today's plan$|# My intentions$", "state"),  # the plan's blocks, the intent's steps
    # How you act, and the schema lines (For kind=...): the engine's instructions; `fields` reads the answer's
    ("act", r"For kind=(?:answer|heard): ", "fields"),
    ("act", r"- keep: yes if you will keep the promise this turn is about, no if you will not\.$", "keep"),
    ("act", r"- aim_on: if that aim is about a trade with them listed here, ", "trade"),  # F3b: the trade-only line
    ("act", r"(?:For kind=[a-z]+: |Reply with JSON only|You are one person living in a village\. |You only know what is "
            r"written below\. |- (?:say_to and say: |action: |Words move nothing: |If someone here can help with a real "
            r"concern|aim_who and aim: |aim_on: |wait_for: |waits: )|Share only the main point naturally|Answer naturally "
            r"in one short conversational line|Keep says brief)", "say"),
    ("schema", r"For kind=[a-z]+: ", "say"),
    # Now: the head of a situation
    ("now", r"Day 9, 9:9\.$", "now"),
    ("now", r"You are (?:at |on your way to the |out in the open, between places\.$)", "state"),
    ("now", r"You are sick \(", "state"),
    ("now", r"Hunger 9/9\.$", "state"),
    ("now", r"You carry ", "state"),
    ("now", r"Food costs 9 X and is sold only at the market", "state"),
    ("now", r"Village goods prices: ", "state"),
    ("now", r"The market has ", "state"),
    ("now", r"(?:You heard N(?:, N)* (?:is|are) sick\.|N(?:, N)* in your family (?:is|are) sick \(|Your recovery: |P\+: )",
     "state"),
    ("now", r"P\+ is here with you\.$|They carry (?:no )?food\.$|They look hungry\.$", "state"),
    ("now", r"Makers: ", "makers"),
    ("now", r"At midnight the village chest takes ", "tithe"),
    ("now", r"Season: day 9 of 9 in the year[;.]", "season"),  # Engine 157 (F8a)
    ("now", r"At the market you get 9 X for each meal sold while you are at work there; there is no wage\.$",
     "commission"),  # Engine 157 (K3)
    ("now", r"N is here\.$", "here"),  # an answer's HERE_FACT
    ("now", r"N(?:, N)* (?:is|are) sick at home and the house has no [a-z]+\.$", "choose"),  # sim_choose's lack
    ("now", r"Cutting wood in the ", "living"),
    ("now", r"Here with you: |Here: ", "here"),
    ("now", r"(?:Today|Yesterday) between you: ", "between"),
    ("now", r"You heard this already, from ", "heard"),
    ("now", r"(?:You hold 9 |One unit of |In your family: |Food in your family: |Who makes [a-z]+:$|- P\+, )", "choose"),
    # a turn's and a dawn's (Living), a deliberation's occasion
    ("now", r"(?:Why it is your turn: |Right now: |N is not here; you could go and find them\.$|You just woke\.$|"
            r"Open promises between you and N: none\.$)", "life"),
    ("now", r"Your family: ", "state"),
    ("now", r"Why you stop to think: |You have too little coin to buy food\.$", "occasion"),
    # an answer's, a heard turn's, a pass's tail
    ("now", r"(?:N said to you: |N just said to you: |You tell them this, which |You are talking with N\.$|"
            r"N asked you to pass it on to N\. |You know N\.$|You have never met N\.$|N asks you |N offers you |"
            r"Today you have given N |You owe N |N owes you |No promise stands between you and them|"
            r"That promise stands\.(?:$| says is what you say back to N, aloud, in one line\.)|"
            r"N promised |You promised |"
            r"Nothing else changes hands in this talk|"
            r"Nothing changed hands\. |You can't give food now|You will(?: not go, now or later|: you go and find N when)|"
            r"You have not yet told N what N asked you to pass on\.$|You told N what N asked you to pass on\.$|"
            r"That visit or promise with N holds nothing \()", "tail"),
    # an answer's own facts no rule reads: the decision the engine drew, a give's or a pay's words
    ("now", r"(?:N is asking you for food, and you have already made up your mind|You have already made up your mind|"
            r"N is not asking you for food|Your answer is |You hand them 9 X now\.$|The trade happens now: |"
            r"They owe you |N handed you |N has just handed you |N offered you |"
            r"Nothing moved from you to N|You do nothing more about it now\.$)",
     "unread"),  # (and sim_typed.gift_said's tapped gift, "N has just handed you X.", first said by a 158 re-roll)
    # sim_typed.gift_said's payment line, and the gate's sentence (G-a, G-b); lowercase answer-tail suffixes stay
    # joined across SENTENCE_CUT (same pattern as "That promise stands." above)
    ("now", rf"(?:N (?:has just paid you|paid you) (?:the {_PAID_ITEM} they owed you(?: just now)?|"
            rf"{_PAID_ITEM}(?: just now)?, (?:toward the {_PAID_ITEM} they owe you; they still owe you {_PAID_ITEM}|"
            rf"the last of the {_PAID_ITEM} they owed you))\.|The other {_PAID_ITEM} is a gift\.)"
            r"(?: says is what you say back to (?:N|them), aloud, in one line\."
            r"| next is what you do after: stay keeps you here talking with them; carry_on ends the talk and you go"
            r" on with your day; leave means you want to get away from them, and you avoid them for a while\."
            r"| tell is (?:who you now agree to pass N's message on to: one person, by name, or nobody\."
            r"|nobody: you already carry 9 messages? from N that you have not yet passed on, and you take no more until"
            r" you have\.))*$", "typed_paid"),
    ("now", r"You answer (?:N|them) now\.|Nothing changes hands in this talk\.$", "feel"),
    # the engine's instructions
    ("now", r"(?:Your action happens now|A new goal replaces|To pursue something|Leave goal empty|A shop block|"
            r"Plan your whole day|Which moments today|Name a person only|For core, write|Not a value or a trait\.$|"
            r"Use only what is written|Your day is over\.$|Think first, in your own way\.$|What do you do about it\?|"
            r"Never copy raw|If you name someone|Do not claim|Do not thank|Do you hand it to them now\?|"
            r"Tell them no\.$|If they ask)", "say"),
    # facts neither tool reads: the audit's scope list
    ("now", r"(?:Working at the |The field will give no more food today\.$|You don't work for pay)", "unread"),  # pay
    ("now", r"As a [a-z]+, you make ", "unread"),  # a trade's goods and tools (Economy._goods_role_line)
    ("now", r"Stall pays \(coin each\): |The goods stall ", "unread"),  # what the stall pays, its stock in words
    ("now", r"You lack [a-z, ]+ for work|Your [a-z]+ is nearly worn out\.$", "unread"),  # Economy._lacks, a tool's wear
    ("now", r"(?:Without [a-z]+ your work goes at half pace|Without wood you make none\.$|You have no [a-z]+ in hand\.$|"
            r"You have no wood |You are running low on |You have wood for |A remedy makes a sickness end sooner\.$)",
     "unread"),  # the choose call's words of a good (sim_choose)
    ("now", r"(?:You just woke and will be ready for bed|It is your bedtime|You are on a task that will take you|"
            r"Your schedule calls for|Your plan calls for|You were on your way|You just offered (?:N |to (?:sell|trade) )|"
            r"You just asked N for 9 X, and have not yet heard their answer\.$|You last saw N |"
            r"When you were at the market at 9:9|"
            r"At work today you would make|Answering work sends you|N's family: )", "unread"),
]
OWNERS_RX = [(w, re.compile(p), o) for w, p, o in OWNERS]
SENTENCE_CUT = r'(?<=[.!?])\s+(?=[A-Z"(\x00])'  # the sealed census's cut between two sentences of "# Now"
ENGINE_ROWS = {}  # (where, shape) -> owner: the rows engine_rows() reads from the checkout's own words


def sentences(text):
    """`text` cut into its sentences as the sealed census cuts a "# Now" section (a quote is one piece)."""
    masked = re.sub(r'"[^"\n]*"', lambda m: "\x00" * len(m.group(0)), text)
    cuts = [0] + [m.end() for m in re.finditer(SENTENCE_CUT, masked)] + [len(text)]
    return [p for p in (text[a:b].strip() for a, b in zip(cuts, cuts[1:])) if p]


def engine_rows():
    """G-c: the census rows read from the engine's own words, so they can't drift from what it says. Each sentence of
    the notes an answer is told where the engine couldn't hold what a line asked (sim_twoway.UNHELD_ANSWER, whose
    values hold UNHELD_ASK and _NOT_BOOKED; sim.BRING_UNHELD) is unheld_note's, which reads them by the listener's
    occasion; Contracts._promise_choice's refusal (contracts.py:747), one sentence a reason (LATER_WHY, then
    OFFER_WHY) and "You can't agree to this now.", is promise_refusal's. None of these words holds a name, a
    number or a quote, so each sentence is its own shape (the sealed shape_of changes nothing in it); a number or
    a quote in a later engine's would be shaped here as the census shapes it (9, "Q")."""
    if not ENGINE_ROWS:
        from asiimov import contracts as CT, sim as S, sim_twoway as TW
        notes = [*TW.UNHELD_ANSWER.values(), TW.UNHELD_ASK, TW._NOT_BOOKED, S.BRING_UNHELD]
        refusals = [f"You can't agree to this, as {r}." for r in [*CT.LATER_WHY.values(), *S.OFFER_WHY.values()]]
        rows = {("now", s): "unheld_note" for x in notes for s in sentences(x)}
        rows.update({("now", s): "promise_refusal" for s in [*refusals, "You can't agree to this now."]})
        for (w, s), o in rows.items():
            s = re.sub(r'"[^"\n]*"', '"Q"', s)
            ENGINE_ROWS[(w, re.sub(r"\d+", "9", s))] = o
    return ENGINE_ROWS


def owner_of(where, shape):
    """What reads a census shape (OWNERS, then the engine's own words: engine_rows), or None."""
    return next((o for w, rx, o in OWNERS_RX if w == where and rx.match(shape)), None) \
        or engine_rows().get((where, shape))


class UnifiedHands(dict):
    """G-a: the sealed log's `hands` (a line's id -> the mind_hands events that read it) as the sealed gate reads it
    in a unified world, for the length of its call: a line whose latest reading is unified (Modern.unified_reading)
    is read as that one reading, plain talk ("tells") or not; any other line as the sealed log has it. Only `get`
    is new: an index (the sealed _take's `hands[line].append`) goes to the sealed log's own."""

    def __init__(self, chk, h, i, base):
        super().__init__()
        self.chk, self.h, self.i, self.base = chk, h, i, base

    def get(self, sid, default=()):
        u = self.chk.unified_reading(self.h, sid, self.i)
        if u is None:
            return self.base.get(sid, default)
        r, plain = u
        return [SimpleNamespace(id=r.id, actor=self.h, kind=r.kind,
                                data={"read": {"act": "tells" if plain else "unified"}})]

    def __getitem__(self, sid):
        return self.base[sid]

    def __contains__(self, sid):
        return sid in self.base


def make_classes(B):
    """The modern checker and its self-test, on the sealed tool's classes `B.Checker` and `B.Mutator`."""

    class Ledger:
        """What changed hands between two villagers, read from the log as it grows (one pass, by event id): a
        `deal` that moved goods, a `kept` or `mended` that handed what gives toward it had not, the ok receipt of
        a give, a food ask's yes, a sale of food, a buy from a maker or supplier, a theft, a lend's `plea` and a
        household's `purse`. Each transfer: (event id, tick, from, to, what `from` handed, what came back, how,
        noticed)."""

        GIVES = {"give_food": "food", "give_coin": "coin"}
        FOOD_ASKS = {"ask_food": "gave", "ask_kin": "kin gave food"}
        BUYS = ("trade", "buy_good", "haggle", "barter", "kin_good")

        def __init__(self, events):
            self.ev = events
            self.n = 0
            self.pairs = collections.defaultdict(list)

        @staticmethod
        def counts(side):
            if not isinstance(side, dict):
                return {}
            out = {k: v for k, v in side.items() if k != "things" and type(v) is int and v > 0}
            if side.get("things"):
                out["things"] = list(side["things"])
            return out

        def transfer(self, e):
            d, k = e.data, e.kind
            if k == "deal":
                if not d.get("ok") or type(d.get("from")) is not int or type(d.get("to")) is not int:
                    return None
                if "gives" in d:
                    g, w = self.counts(d.get("gives")), self.counts(d.get("gets"))
                else:
                    g = {"food": d["food"]} if type(d.get("food")) is int and d["food"] > 0 else {}
                    w = {"coin": d["coin"]} if type(d.get("coin")) is int and d["coin"] > 0 else {}
                return (d["from"], d["to"], g, w, "deal") if g or w else None
            if k in ("kept", "mended"):
                moved = {g: n for g, n in (d.get("gives") or {}).items() if type(n) is int}
                for r in d.get("payments", ()):
                    x = self.ev[r].data if type(r) is int and 0 <= r < len(self.ev) else {}
                    g = self.GIVES.get(x.get("action"))
                    if g is not None and type(x.get("pays")) is int:
                        moved[g] = moved.get(g, 0) - x["pays"]
                moved = {g: n for g, n in moved.items() if n > 0}
                to = d.get("to")
                if to is None and type(d.get("breach")) is int and 0 <= d["breach"] < len(self.ev):
                    to = self.ev[d["breach"]].data.get("to")
                return (e.actor, to, moved, {}, k) if moved and type(to) is int else None
            if k == "plea":
                return (d["to"], e.actor, {"food": 1}, {}, "lent") \
                    if d.get("yes") and d.get("rule") == "lend" and type(d.get("to")) is int else None
            if k == "purse":
                return (d["from"], e.actor, {"coin": d["coin"]}, {}, "gift") \
                    if type(d.get("from")) is int and type(d.get("coin")) is int and d["coin"] > 0 else None
            if k != "receipt" or not d.get("ok"):
                return None
            act, why, to = d.get("action"), d.get("why"), d.get("to")
            if act == "steal":
                return (d["victim"], e.actor, {"food": 1}, {}, "stole") if type(d.get("victim")) is int else None
            if type(to) is not int:
                return None
            if act in self.GIVES and why in ("gave", "paid"):
                g = self.GIVES[act]
                return (e.actor, to, {g: d[g]}, {}, "gift") if type(d.get(g)) is int and d[g] > 0 else None
            if self.FOOD_ASKS.get(act) == why:
                return to, e.actor, {"food": 1}, {}, "gift"
            if act == "buy_from" and why == "sold":
                return to, e.actor, {"food": 1}, {}, "sold"
            if act in self.BUYS and why in ("supplied", "bought good", "bought"):
                goods = self.counts(d.get("goods"))
                back = {"coin": d["coin"]} if type(d.get("coin")) is int and d["coin"] > 0 else \
                    {"food": d["food"]} if act == "barter" and type(d.get("food")) is int and d["food"] > 0 else {}
                if not goods:
                    return (e.actor, to, back, {}, "supply") if back else None
                return to, e.actor, goods, back, "deal"
            return None

        def sync(self, upto):
            while self.n < min(upto, len(self.ev)):
                e = self.ev[self.n]
                x = self.transfer(e)
                if x is not None and type(x[0]) is int and type(x[1]) is int and x[0] != x[1]:
                    self.pairs[frozenset(x[:2])].append((e.id, e.tick, *x, bool(e.data.get("noticed"))))
                self.n += 1

        def between(self, me, other, before, after=-1, since=0):
            """The transfers between `me` and `other` with event ids in (after, before) at tick `since` or later,
            oldest first, as `me` knows them: (id, tick, what me handed, what other handed, how, me is from). A
            theft `me` suffered unseen is no part of what it knows."""
            self.sync(before)
            out = []
            for eid, tick, frm, to, gives, back, how, noticed in self.pairs.get(frozenset((me, other)), ()):
                if eid <= after or eid >= before or tick < since:
                    continue
                if how == "stole" and frm == me and not noticed:
                    continue
                out.append((eid, tick, gives if frm == me else back, back if frm == me else gives, how, frm == me))
            return out

    class Lifetime:
        """A pair's lifetime record (living persistence: own_acts.OwnActs.history's "Lifetime from A to B — gifts G,
        loans L, promises broken K, made good M."), read from the log as it grows: by (from, to), each gift (something
        handed for nothing, asked or not: a give, an ask's yes, a met ask or a gift deal, and a give paid toward a debt
        past what it owed), each loan (a plea lent), each breach and each mend."""

        GIVES = {"give_food": "food", "give_coin": "coin"}

        def __init__(self, events):
            from asiimov.sim_base import offer_empty
            self.ev, self.n, self.pairs = events, 0, collections.defaultdict(collections.Counter)
            self.empty = offer_empty  # a side with nothing in it, in the engine's own terms

        def sync(self, upto):
            while self.n < min(upto, len(self.ev)):
                self.take(self.ev[self.n])
                self.n += 1

        def take(self, e):
            d, k, add = e.data, e.kind, (lambda a, b, what: self.pairs[(a, b)].update([what]))
            if k == "receipt":
                act, why = d.get("action"), d.get("why")
                if (act, why) in (("ask_kin", "kin gave food"), ("ask_food", "gave")):
                    add(d["to"], e.actor, "gift")
                elif act in self.GIVES and why == "gave":
                    add(e.actor, d["to"], "gift")
                elif act in self.GIVES and why == "paid" and d.get(self.GIVES[act], 0) > d.get("pays", 0):
                    add(e.actor, d["to"], "gift")  # part B: what it handed past the debt is a gift
            elif k == "plea" and d.get("yes") and d.get("rule") == "lend":
                add(d["to"], e.actor, "loan")
            elif k == "deal" and d.get("ok"):
                if d.get("move") == "asks_food":
                    add(d["from"], d["to"], "gift")
                elif d.get("move") == "offer":
                    dec = next((self.ev[p] for p in e.parents if self.ev[p].kind in ("decided", "mind_decide")), None)
                    if dec is None and self.empty(d.get("gets") or {}):
                        add(d["from"], d["to"], "gift")  # deal-1's gift: it wants nothing back
                    elif dec is not None and self.empty(dec.data.get("gives") or {}) and "later" not in dec.data:
                        add(d["to"], d["from"], "gift")  # a met ask, nothing promised
            elif k in ("breach", "mended"):
                add(e.actor, d["to"], k)

        def said(self, a, b, an, bn, upto):
            """The line of a to b ("you" for the holder), or None where the log holds nothing of a to b."""
            self.sync(upto)
            c = self.pairs.get((a, b))
            if not c:
                return None
            return (f"Lifetime from {an} to {bn} — gifts {c['gift']}, loans {c['loan']}, promises broken "
                    f"{c['breach']}, made good {c['mended']}.")

    class ModernLog(B.Log):
        """The sealed log, with the first-hand holders and the facts of Engine 157's two civic claims (claims.WORDS'
        gave_chest and worked_for): a gift to the village (a `chest_gift`) held by each one awake beside the giver as
        it was made, "P gave X to the village in front of W"; work done for someone (a `produce` with `for`) held by
        that one where it was there and awake as the unit was made, or from the give of food that cites it after,
        "P worked WHERE for W". Who was beside whom is the world's as the act lands, which Hooks records then (the
        log keeps no such fact): `chest_seen` (gift id -> ids) and `work_seen` (produce id -> (told then, WHERE)).
        G-a and typed_paid read three more, from the log alone: `readings` (a line's id -> the mind_interpret,
        mind_yesno and mind_hands events that read it, in log order: those Typed._plain_line scans), `toward`
        ((contract, clause) -> every receipt paid toward it: Contracts._payments) and `paid_to` ((giver, getter) ->
        the ok gives paid toward a debt and the ok settles, in log order). `unified` is the genesis talk stake as
        _plain_line reads it: `acts` and `sayback`, where a line is read by interpret (and yesno), not by hands."""

        def __init__(self, *x, **k):
            self.chest_seen, self.work_seen = {}, {}
            self.readings = collections.defaultdict(list)
            self.toward = collections.defaultdict(list)
            self.paid_to = collections.defaultdict(list)
            super().__init__(*x, **k)
            genesis = k.get("genesis", x[1] if len(x) > 1 else None)
            talk = ((genesis.data.get("population") or {}).get("stakes") or {}).get("talk") if genesis else None
            self.unified = bool(talk and talk.get("acts") and talk.get("sayback"))
            self.talk_typed = bool(talk and talk.get("typed"))

        def _take(self, e):
            super()._take(e)
            d = e.data
            if e.kind in ("mind_interpret", "mind_yesno", "mind_hands") and e.parents and type(e.parents[0]) is int:
                self.readings[e.parents[0]].append(e)
            elif e.kind == "receipt":
                if type(d.get("toward")) is list and len(d["toward"]) == 2:
                    self.toward[tuple(d["toward"])].append(e.id)
                if d.get("ok") and type(d.get("to")) is int and (
                        d.get("why") == "paid" and "toward" in d or d.get("action") == "settle"):
                    self.paid_to[(e.actor, d["to"])].append(e.id)
            if e.kind == "chest_gift":
                for w in sorted(self.chest_seen.get(e.id, ())):
                    self.party[w].append(e.id)
            elif e.kind == "produce" and type(d.get("for")) is int and self.work_seen.get(e.id, (False,))[0]:
                self.party[d["for"]].append(e.id)
            elif e.kind == "receipt" and d.get("action") == "give_food" and d.get("ok") and type(d.get("to")) is int:
                for p in e.parents:  # lane I (Talk._give): food handed to the one it was worked for, citing the work
                    pe = self.ev[p] if type(p) is int and 0 <= p < len(self.ev) else None
                    if pe is not None and pe.kind == "produce" and pe.actor == e.actor \
                            and pe.data.get("for") == d["to"] and p not in self.party[d["to"]]:
                        self.party[d["to"]].append(p)

        def claim_facts(self, o, before):
            out = super().claim_facts(o, before)
            e, d = self.ev[o], self.ev[o].data
            if e.kind == "chest_gift":
                x = f"{d['coin']} coin" if "coin" in d else f"{d.get('food')} food"
                out += [("gave_chest", e.actor, w, x, None) for w in sorted(self.chest_seen.get(o, ()))]
            elif e.kind == "produce" and type(d.get("for")) is int and o in self.work_seen:
                out.append(("worked_for", e.actor, d["for"], self.work_seen[o][1], None))
            return out

    class Modern(B.Checker):
        """The sealed rules, with Engine 155's and 156's lines read and peeled first (see the module's docstring)."""

        def __init__(self, log, cover_names=None):
            super().__init__(log, cover_names)
            from asiimov.sim_base import offer_side
            self.offer_side = offer_side
            self.ledger = Ledger(log.ev)
            self._asked = (None, None, 10 ** 12)  # find_claim's via, teller and before, for claim_ok's gave_chest
            N = self.NM
            self.rx = SimpleNamespace(
                between=re.compile(r"(?P<head>Today|Yesterday) between you: (?P<items>.+?); nothing else changed "
                                   r"hands\."),
                heard=re.compile(rf"(?<= )You heard this already, from (?P<x>{N}) (?P<when>at \d\d:\d\d|yesterday|"
                                 rf"on Day \d+)\."),
                answer_to=re.compile(rf" You answer (?P<x>{N}) now\."),
                kin=re.compile(r" They are your family and you share a home(?:; you have talked on (?:(?P<one>one) "
                               r"day|(?P<n>\d+) days))?\."),
                makers=re.compile(r"(?:^| )Makers: (?P<parts>[^.]+)\.(?=\s|$)"),
                tithe=re.compile(r"(?:^| )At midnight the village chest takes (?P<r>\d+) in 100 of the coin you hold "
                                 r"over (?P<f>\d+)\.(?=\s|$)"),
                aim_line=re.compile(rf"^- (?P<n>{N}): (?P<do>.*) \(set (?P<when>today at \d\d:\d\d|yesterday|"
                                    rf"on Day \d+)\)(?P<since>; since then: .*)?$"),
                since=re.compile(r"; since then: (?P<items>.+?)(?=\)$|, and (?:[A-Z][^,]*?) is here with you\.$|"
                                 r"\. [A-Z][^.]*? is not here; you could go and find them\.$|\.$|$)"),
                life_here=re.compile(rf"^Here with you: (?P<list>.*?)(?: and (?P<more>\d+) others?)?\.$"),
                here=re.compile(r"(?:^| )Here: (?P<list>.*?)\.(?= [A-Z]|$)"),
                person=re.compile(rf"(?P<n>{N}) \((?P<role>[a-z]+)(?P<tags>(?:, [a-z ]+)*)\)"),
                speaker=re.compile(rf"(?:^| )(?P<s>{N})(?: said to you: \"| asks you for | offers you )"),
                # Engine 157
                compact=re.compile(rf"^- (?:(?P<lead>day (?P<d>\d+)|today|yesterday|Day (?P<D>\d+)) )?(?P<h1>\d\d):"
                                   rf"(?P<m1>\d\d)–(?P<h2>\d\d):(?P<m2>\d\d) talked with (?P<b>{N}) (?P<pl>.+) "
                                   rf"\((?P<k>\d+) times\)$"),
                season=re.compile(r"(?:^| )(?P<s>Season: day \d+ of \d+ in the year[^.]*\.)(?=\s|$)"),
                commission=re.compile(r"(?:^| )At the market you get (?P<c>\d+) coin for each meal sold while you "
                                      r"are at work there; there is no wage\.(?=\s|$)"),
                wage=re.compile(r"(?:^| )Working at the [a-z_0-9]+ pays \d+ coin about every \d+ hours\."),
                kept=re.compile(rf"^- kept:(?P<x>\d+): (?P<n>{N}) kept their word to (?P<v>me|someone|{N}) \((?:heard "
                                rf"from (?P<y>{N})|(?P<ps>people say))\)$"),
                lifetime=re.compile(rf"^Lifetime from (?P<a>you|{N}) to (?P<b>you|{N}) — gifts \d+, loans \d+, "
                                    rf"promises broken \d+, made good \d+\.$"),
                here_fact=re.compile(rf"(?:^|(?<= ))(?P<x>{N}) is here\.(?=\s|$)"),
                keep_why=", and whether you keep your word is up to you.",
                # G-c: sim_typed.gift_said's payment line (the whole, still and last forms; tapped "has just paid
                # you", else " just now"), and what past it was a gift
                paid=re.compile(rf"(?:^|(?<= ))(?P<x>{N}) (?P<did>has just paid you|paid you) "
                                rf"(?:the (?P<whole>[^.;]+?) they owed you(?P<wnow> just now)?|"
                                rf"(?P<pays>[^.;,]+?)(?P<pnow> just now)?, "
                                rf"(?:toward the (?P<of>[^.;]+?) they owe you; they still owe you (?P<still>[^.;]+?)|"
                                rf"the last of the (?P<last>[^.;]+?) they owed you))\."
                                rf"(?: The other (?P<extra>[^.;,]+?) is a gift\.)?(?=\s|$)"),
                refusal=re.compile(r" You can't agree to this(?:, as (?P<r>[^.]+)| now)\. Tell them no\."),  # :747
            )
            # the engine's own words and readings the gate's rules hold a line to (G-a, G-b, G-c, contracts.py:747)
            from asiimov import contracts as CT, sim as S, sim_base as SBM, sim_twoway as TW, sim_typed as ST
            from asiimov.interpret import INTERPRET_LINE
            from asiimov.sim_talk import is_price_inquiry
            from asiimov.sim_typed import YESNO_VALUES, typed_gift
            self.words = SimpleNamespace(
                unheld=dict(TW.UNHELD_ANSWER), bring=S.BRING_UNHELD, later_why=dict(CT.LATER_WHY),
                offer_why=dict(S.OFFER_WHY), line=INTERPRET_LINE, neither=YESNO_VALUES[2], inquiry=is_price_inquiry,
                gift=typed_gift, ask_wait=SBM.ASK_WAIT_TICKS, gives=dict(ST.GIVES),
                notes=sorted({x for x in [*TW.UNHELD_ANSWER.values(), S.BRING_UNHELD] if x}, key=len, reverse=True))
            self.prompt_now = ""  # the prompt being read (check, ModernMutator.run): a declared settle is in its schema
            self.request_now = None  # (agent, kind, view, parents) of the mind request being built (Hooks)
            self.notes = [(re.compile("^" + rx + "$"), fn) for rx, fn in self.modern_notes()] + self.notes
            g = log.ev[0].data if log.ev else {}
            self.engine = int(g["engine"]) if str(g.get("engine", "")).isdigit() else 0
            self.stakes = (g.get("population") or {}).get("stakes") or {}
            self.talks = SimpleNamespace(n=0, by=collections.defaultdict(list))  # F7: each one's talks, log order
            self.lifetimes = Lifetime(log.ev)

        # ------------------------------------------------------------------------------ the prompt
        def check(self, prompt, agent, kind, tick, idx):
            dump = os.environ.get("C1_DUMP")
            if dump:
                self.dumped = getattr(self, "dumped", collections.Counter())
                if self.dumped[kind] < 4:
                    self.dumped[kind] += 1
                    with open(dump, "a") as f:
                        f.write(json.dumps({"kind": kind, "agent": agent, "tick": tick, "idx": idx,
                                            "prompt": prompt}) + "\n")
            self.prompt_now = prompt
            prompt = self.compact_peel(prompt, agent, kind, tick, idx)
            if kind == "choose":
                prompt = self.choose(prompt, agent, tick, idx)
            elif getattr(self, "live", None) is not None:
                self.goals(prompt, agent, {"agent": agent, "kind": kind, "tick": tick, "idx": idx})
            prompt = self.trade_check(prompt, agent, kind, tick, idx)
            return super().check(prompt, agent, kind, tick, idx)

        # ------------------------------------------------------------------------------ E157: a gift many saw
        def find_claim(self, s, holder, you, hops_known=None, via=None, teller=None, before=10 ** 12, first=None,
                       every=False, cands=None, out_before=None):
            """The sealed rule, with what it was asked kept for claim_ok while it reads."""
            was, self._asked = self._asked, (via, teller, before)
            try:
                return super().find_claim(s, holder, you, hops_known, via, teller, before, first, every, cands,
                                          out_before)
            finally:
                self._asked = was

        def claim_ok(self, k, g, q, o, me, you, hops, holder=None, out="", out_before=10 ** 12):
            """The sealed rule. A gift to the village (gave_chest) has a fact for each one who saw it (ModernLog), so
            the one it names as there is, as every single-fact claim's is: the holder itself at hop 0 ("me"), and at
            hop 1 the one who told it (who held it first-hand) before the line; past that nobody is named."""
            why = super().claim_ok(k, g, q, o, me, you, hops, holder, out, out_before)
            if why is not None or k != "gave_chest" or hops >= 2 or holder is None or "w" not in g:
                return why
            via, teller, before = self._asked
            seen = {holder} if hops == 0 else {
                y for eid, oo, hh, y, _ in self.log.recv.get(holder, ()) if oo == o and hh == 1 and eid < before
                and (via is None or eid == via) and (teller is None or y == teller)}
            return None if self.role_id(g["w"], me, you)[1] in seen else "who"

        # ------------------------------------------------------------------------------ F3b: an aim about a trade
        @staticmethod
        def trade_split(prompt):
            """A turn's aim_on shape: (its match or None, its trade sides, the rest of its sides, none too)."""
            sh = re.search(r'"aim_on":"([^"]*)"', prompt)
            opts = sh.group(1).split("|") if sh else []
            trade = [o for o in opts if o.startswith(("selling ", "buying "))]
            return sh, trade, [o for o in opts if o not in trade]

        @classmethod
        def trade_strip(cls, prompt):
            """The prompt as the sealed aim_on rule knows it: the trade sides out of the reply's shape (the shape
            itself where none alone would be left), the trade tail off the aim_on line, the trade-only line gone."""
            sh, trade, rest = cls.trade_split(prompt)
            if trade:
                if any(o != "none" for o in rest):
                    prompt = prompt.replace(sh.group(0), '"aim_on":"' + "|".join(rest) + '"', 1)
                else:
                    cut = "," + sh.group(0) if "," + sh.group(0) in prompt else sh.group(0)
                    prompt = prompt.replace(cut, "", 1)
            return prompt.replace(TRADE_TAIL, "").replace("\n" + TRADE_LINE, "")

        def trade_check(self, prompt, h, kind, tick, idx):
            """F3b (Engine 157, aim_trade; sim_living.Living._aim_sides): a wanting turn's trade sides are the trades
            the state holds open at the prompt (trade_want), in that order, after the ledger's sides and before none;
            the aim_on line ends in the trade tail where any is offered (and is the trade-only line where nothing
            else is), and no prompt says a trade, the tail or that line otherwise. Returns the prompt with all of it
            taken out (trade_strip), for the sealed aim_on rule."""
            sh, trade, rest = self.trade_split(prompt)
            tail, only = TRADE_TAIL in prompt, TRADE_LINE in prompt
            L, cfg = self.log, self.log.living or {}
            reply = next((x for x in prompt.split("\n") if x.startswith("Reply with JSON only: ")), "")
            offers = self.trade_offers(prompt, kind)
            if not (trade or tail or only or offers):
                return prompt
            ctx = {"agent": h, "kind": kind, "tick": tick, "idx": idx}
            n0 = self.count_of("trade")
            self.cov["trade/turns"] += offers
            self.cov["trade/offered"] += len(trade)
            got, said = [], {}
            for o in trade:
                m = re.match(rf"^selling (?P<n>{self.NM}) (?P<g>[a-z]+)$|"
                             rf"^buying (?P<g2>[a-z]+) from (?P<n2>{self.NM})$", o)
                x = None if m is None else ("sell", self.good_of_bare(m.group("g")), L.ids.get(m.group("n"))) \
                    if m.group("n") else ("buy", self.good_of_bare(m.group("g2")), L.ids.get(m.group("n2")))
                if x is None or x[2] is None:
                    self.bad("trade", "unparsed", o, ctx)
                    continue
                got.append(x)
                said[x] = o
            others = [o for o in rest if o != "none"]
            if trade and not offers:
                self.bad("trade", "stray", sh.group(0)[:200], ctx,
                         f"a {kind} prompt, row {cfg.get('aim_trade')}, aims {'aim_who' in reply}")
            elif offers:
                want = self.trade_want(h)
                for x in got:
                    if x in want:
                        self.ok("trade")
                    else:
                        self.bad("trade", "side", said.get(x, str(x)), ctx, self.trade_why(h, *x))
                for x in want:
                    if x not in got:
                        self.bad("trade", "missing", f"{x[0]} {x[1]} with {L.names[x[2]]}", ctx,
                                 f"offered: {'|'.join(trade) or 'none'}")
                if set(got) == set(want) and got != want or sh and sh.group(1).split("|") != others + trade + ["none"]:
                    self.bad("trade", "order", (sh.group(0) if sh else "")[:240], ctx, f"log: {want}")
            ln = next((x for x in prompt.split("\n") if x.startswith("- aim_on: ")), None)
            if trade:
                if ln is None or not ln.endswith(TRADE_TAIL):
                    self.bad("trade", "tail_missing", (ln or reply)[:240], ctx)
                elif (ln == TRADE_LINE + TRADE_TAIL) == bool(others):
                    self.bad("trade", "line", ln[:240], ctx, f"other sides offered: {others}")
                else:
                    self.ok("trade")
            elif tail or only:
                self.bad("trade", "tail_stray" if tail else "line_stray", (ln or "")[:240], ctx, "no trade is offered")
            if offers and not trade and self.count_of("trade") == n0:
                self.ok("trade")
            return self.trade_strip(prompt)

        def count_of(self, cls):
            return sum(v for (c, s), v in self.count.items() if c == cls and s != "lines")

        def trade_offers(self, prompt, kind):
            """Whether a prompt owes the trades the state holds open: a wanting turn (its reply holds an aim) in a
            world whose living stake has the rows aim_on and aim_trade (Living._aim_sides' gate)."""
            cfg = self.log.living or {}
            reply = next((x for x in prompt.split("\n") if x.startswith("Reply with JSON only: ")), "")
            return kind == "turn" and self.live is not None and '"aim_who":"NAME or nobody"' in reply \
                and cfg.get("triggers") == "wants" and bool(cfg.get("aim_on")) and bool(cfg.get("aim_trade"))

        def trade_want(self, h):
            """The trades a wanting turn offers as the state stands (Living._aim_sides, _trade_open): with each
            villager awake at the holder's place (a player's body: in reach, Sim._near), by id, each good of the
            world's table in its order, to sell (the holder holds one, and their trade uses it) and then to buy
            (their trade makes it, and the holder's uses it), TRADE_SIDES at most: [(how, good, id)]."""
            st = self.live.state
            ag, a = st["agents"], st["agents"][h]
            items = ((st.get("stakes") or {}).get("goods") or {}).get("items") or {}
            held = (st.get("player") or {}).get("agent")
            out = []
            for o in ag:
                if o["id"] == h or o["asleep"]:
                    continue
                if not (self.live._near(a, o) if held in (h, o["id"]) else
                        a["place"] is not None and o["place"] == a["place"]):
                    continue
                for g, row in items.items():
                    for how, seller, buyer in (("sell", a, o), ("buy", o, a)):
                        if buyer["role"] in row["users"] and len(out) < TRADE_SIDES and (
                                seller["inv"].get(g, 0) >= 1 if how == "sell" else row.get("maker") == seller["role"]):
                            out.append((how, g, o["id"]))
            return out

        def trade_why(self, h, how, g, x):
            """Why a trade side said is not one trade_want holds, in the state's words."""
            st = self.live.state
            a, o = st["agents"][h], st["agents"][x]
            row = (((st.get("stakes") or {}).get("goods") or {}).get("items") or {}).get(g)
            seller, buyer = (a, o) if how == "sell" else (o, a)
            return ("not a good of the world's table" if row is None else "they are asleep" if o["asleep"] else
                    f"they are at {o['place']}, the holder at {a['place']}" if o["place"] != a["place"] else
                    f"a {buyer['role']} doesn't use it" if buyer["role"] not in row["users"] else
                    "the seller holds none" if how == "sell" and seller["inv"].get(g, 0) < 1 else
                    f"a {seller['role']} doesn't make it" if how == "buy" and row.get("maker") != seller["role"] else
                    f"past the first {TRADE_SIDES}")

        def bad(self, cls, sub, line, ctx, why=""):
            super().bad(cls, sub, line, ctx, why)
            if sub == "unparsed" and isinstance(line, str):  # what no rule reads yet, by shape, for the next rule
                k = (f"unparsed/{cls}", self.shape_of(line[:300]))
                self.shapes[k] += 1
                self.shape_sample.setdefault(k, {"agent": ctx.get("agent"), "kind": ctx.get("kind"),
                                                 "tick": ctx.get("tick"), "idx": ctx.get("idx"), "text": line[:400]})

        # ------------------------------------------------------------------------------ F7: a run of one talk
        def compact_peel(self, prompt, h, kind, tick, idx):
            """ "# Today"'s compacted talk rows (Engine 157, memory._compact_talks), each read against the log
            (compact_line) and said to the sealed rules as the row's first note, the tick it stands at (a row that
            fails is taken out, so it is reported once)."""
            if " times)" not in prompt:
                return prompt
            secs = re.split(r"\n\n(?=# )", prompt)
            ctx = {"agent": h, "kind": kind, "tick": tick, "idx": idx}
            changed = False
            for j, sec in enumerate(secs):
                if not sec.startswith("# Today\n"):
                    continue
                out = []
                for ln in sec.split("\n"):
                    m = self.rx.compact.match(ln)
                    if m is None:
                        out.append(ln)
                        continue
                    changed = True
                    first = self.compact_line(h, m, ctx)
                    if first is not None:
                        out.append(first)
                secs[j] = "\n".join(out)
            return "\n\n".join(secs) if changed else prompt

        def talk_seq(self, h, day, before):
            """The holder's talks of `day` (counted from 0) before event `before`, in log order: (tick, (partner,
            the place as its note says it, sim_talk._note_place)). Each `talk` writes each of the two one note."""
            tk, ev = self.talks, self.log.ev
            memo = self.__dict__.setdefault("place_memo", {})  # a note's place words: the homes never move
            while tk.n < min(before, len(ev)):
                e = ev[tk.n]
                if e.kind == "talk" and type(e.data.get("with")) is int and type(e.actor) is int:
                    for x, y in ((e.actor, e.data["with"]), (e.data["with"], e.actor)):
                        p = e.data.get("place")
                        if (p, x, y) not in memo:
                            memo[(p, x, y)] = self.place_said(p, x, y)
                        tk.by[x].append((e.id, e.tick, (y, memo[(p, x, y)])))
                tk.n += 1
            rows = tk.by.get(h, ())
            k = bisect.bisect_left(rows, day * TPD, key=lambda r: r[1])
            out = []
            for eid, t, w in rows[k:]:
                if t >= (day + 1) * TPD:
                    break
                if eid < before:
                    out.append((t, w))
            return out

        def compact_line(self, h, m, ctx):
            """ "[day D ]HH:MM–HH:MM talked with N at P (K times)": a run of K notes of one talk, one after another in
            the holder's day (memory._compact_talks), so K of its talks of that day in a row, each with N and noted at
            P, with no talk of other words between them (its note would end the run), the first at the row's first time
            and the last at its last. Returns the row's first note, as the sealed rules read it, or None."""
            L, t_now = self.log, ctx["tick"]
            key = (h, t_now, "compact", m.group(0))
            said = self.__dict__.setdefault("compact_said", {})
            if key in self.seen:
                return said.get(key)
            self.seen.add(key)
            nd = t_now // TPD + 1
            day = int(m.group("d")) if m.group("d") else int(m.group("D")) if m.group("D") else \
                nd - 1 if m.group("lead") == "yesterday" else nd
            t1 = B.tick_of(day, int(m.group("h1")), int(m.group("m1")))
            t2 = B.tick_of(day, int(m.group("h2")), int(m.group("m2")))
            b, pl, k, line = L.ids.get(m.group("b")), m.group("pl"), int(m.group("k")), m.group(0)
            first = (f"- {m.group('lead') + ' ' if m.group('lead') else ''}{m.group('h1')}:{m.group('m1')} talked with "
                     f"{m.group('b')} {pl}")
            self.cov["compact/k_" + ("2" if k == 2 else "3+")] += 1
            self.cov["compact/dated"] += bool(m.group("lead"))
            if k < 2:
                return self.bad("compact", "count", line, ctx, "a run of one is its own note")
            if t2 < t1 or max(int(m.group("m1")), int(m.group("m2"))) % 10:
                return self.bad("compact", "times", line, ctx, "its last time before its first, or off the tick")
            if t2 > t_now:
                return self.bad("compact", "after_now", line, ctx, f"built at {clock(t_now)} on Day {nd}")
            seq = self.talk_seq(h, day - 1, ctx["idx"])
            want = (b, pl)
            if self.compact_fits(seq, t1, t2, k, want):
                said[key] = first
                self.ok("compact")
                return first
            same = [t for t, w in seq if w == want]
            sub = "no_talk" if not same else "first" if t1 not in same else "last" if t2 not in same else "count"
            return self.bad("compact", sub, line, ctx,
                            f"log: {sum(t1 <= t <= t2 for t in same)} such talks from {clock(t1)} to {clock(t2)}, "
                            f"{sum(t1 <= t <= t2 and w != want for t, w in seq)} of other words between")

        @staticmethod
        def compact_fits(seq, t1, t2, k, want):
            """Whether `k` talks one after another in `seq` (talk_seq) all say `want`, the first at t1, the last at
            t2."""
            for s, (t, w) in enumerate(seq):
                e = s + k - 1
                if t == t1 and w == want and e < len(seq) and seq[e][0] == t2 \
                        and all(seq[x][1] == want for x in range(s, e + 1)):
                    return True
            return False

        # ------------------------------------------------------------------------------ K2: a kept word heard of
        def belief(self, h, line, ctx):
            m = self.rx.kept.match(line)
            return super().belief(h, line, ctx) if m is None else self.kept_line(h, m, line, ctx)

        def kept_words(self, h, r):
            """(whom the word was kept to, the teller's name or None) as reception `r` (eid, origin, hops, teller,
            relay) words the belief it sets (contracts._heard_kept, as _heard_word words a broken one): "me" for the
            holder at any hop, else the name one hop on and "someone" further out; "people say" (None) past the last
            quoted hop, which a tell never is."""
            L = self.log
            eid, o, hh, y, relay = r
            to = L.ev[o].data.get("to")
            hearsay = bool(L.hearsay) and hh >= len(L.quote) and not relay
            return ("me" if to == h else L.names.get(to) if hh <= 1 else "someone"), \
                (None if hearsay else L.names.get(y))

        def kept_states(self, h, x, i):
            """What `h` may hold of x's word before event i, as the set of (the reception that set kept:x, or None;
            whether broke:x stands), every state the log leaves open (contracts._heard_kept, _unkept, _heard_word,
            _mend): a claim taken up or not (one held as good already, or pushed out at once by the stake's keep, is
            no fact of the log), a heard breach that set broke:x or not, a heard repair that lifted it or not. A breach
            of x's to h sets broke:x and ends kept:x; its repair ends broke:x where no other of x's breaches to h stands
            (else broke:x is said anew, and kept:x ends again); a kept claim of x's sets kept:x where neither stands."""
            L = self.log
            own = [b for b in L.breach_of if b < i and L.ev[b].actor == x and L.ev[b].data.get("to") == h]
            marks = [(b, "own_breach", None) for b in own] + \
                [(L.mended[b], "own_mend", None) for b in own if L.mended.get(b, 10 ** 12) < i]
            for r in L.recv.get(h, ()):
                o = L.ev[r[1]]
                if r[0] < i and o.actor == x and o.kind in ("kept", "breach", "mended"):
                    marks.append((r[0], o.kind, r))
            states = {(None, False)}
            for at, what, r in sorted(marks, key=lambda mk: mk[0]):
                standing = any(b < at < L.mended.get(b, 10 ** 12) for b in own)
                if what == "own_breach":
                    states = {(None, True)}
                elif what == "own_mend":
                    states = {(None, True)} if standing else {(k, False) for k, _ in states}
                elif what == "breach":  # heard: sets broke:x where none stands and it was taken up
                    if any(not b for _, b in states):
                        states.add((None, True))
                elif what == "mended":  # heard: may lift a heard broke:x, never one of x's own to h
                    if not standing:
                        states |= {(k, False) for k, b in states if b}
                elif x != h:
                    states |= {(r, False) for k, b in states if k is None and not b}
            return states

        def kept_line(self, h, m, line, ctx):
            """ "- kept:X: N kept their word to V (heard from Y)" (or "(people say)"; Engine 157 K2, --standing): a
            claim of a `kept` of X's that the holder took up from Y (or as hearsay), the one that set the belief, V as
            that claim has it at its hop; in a world with the standing stake, never beside broke:X, and never while a
            breach of X's to the holder stands (kept_states)."""
            L, i = self.log, ctx["idx"]
            x = int(m.group("x"))
            self.cov["kept/lines"] += 1
            self.cov["kept/" + ("people_say" if m.group("ps") else "heard")] += 1
            if not self.stakes.get("standing"):
                return self.bad("kept", "no_stake", line, ctx, "the world has no standing stake")
            if L.names.get(x) != m.group("n"):
                return self.bad("kept", "who", line, ctx, f"kept:{x} is {L.names.get(x)}'s")
            if f"\n- broke:{x}: " in "\n" + ctx.get("prompt", ""):
                return self.bad("kept", "both", line, ctx, f"beside broke:{x}")
            held = [r for r, _ in self.kept_states(h, x, i) if r is not None]
            if not held:
                own = [b for b in L.breach_of if b < i and L.ev[b].actor == x and L.ev[b].data.get("to") == h
                       and L.mended.get(b, 10 ** 12) >= i]
                return self.bad("kept", "breach" if own else "no_cause", line, ctx,
                                f"a breach of theirs to the holder stands ({own[-1]})" if own else
                                "no kept claim of theirs could have set it")
            said = (m.group("v"), m.group("y"))
            words = {self.kept_words(h, r) for r in held}
            if said in words:
                return self.ok("kept")
            if not any(t == said[1] for _, t in words):
                return self.bad("kept", "teller", line, ctx, f"set by: {sorted(words, key=str)}")
            self.bad("kept", "victim", line, ctx, f"set by: {sorted(words, key=str)}")

        # ------------------------------------------------------------------------------ words of the ledger
        def thing_kind(self, i):
            live = self.live
            x = live.thing(i) if live is not None and hasattr(live, "thing") else None
            return (x or {}).get("kind", "thing")

        def side_said(self, side):
            words = {k: v for k, v in side.items() if k != "things"}
            if side.get("things"):
                words["things"] = [self.thing_kind(i) for i in side["things"]]
            return self.offer_side(words)

        def handed_said(self, x):
            """A transfer as said to its `me` (plan 05's W1-W9 words: who handed whom what, and how)."""
            _, _, mine, theirs, how, first = x
            m = self.side_said(mine) if mine else ""
            t = self.side_said(theirs) if theirs else ""
            if how in ("kept", "mended"):
                tail = " as promised" if how == "kept" else " you owed them" if first else " they owed you"
                return f"you handed them {m}{tail}" if first else f"they handed you {t}{tail}"
            if how == "lent":
                return f"you lent them {m}" if first else f"they lent you {t}"
            if how == "stole":
                return f"they took {m} from you" if first else f"you took {t} from them"
            if how == "sold":
                return f"you sold them {m}" if first else f"they sold you {t}"
            if how == "supply":
                return f"you paid them {m} for supplies" if first else f"they paid you {t} for supplies"
            if m and t:
                if set(theirs) == {"coin"}:
                    return f"you sold them {m} for {t}"
                if set(mine) == {"coin"}:
                    return f"you bought {t} from them for {m}"
                return f"you traded them {m} for {t}"
            return f"you gave them {m}" if m else f"they gave you {t}"

        def items_said(self, moved, when):
            shown = moved[-HANDED_SHOWN:]
            more = len(moved) - len(shown)
            return "; ".join(f"{self.handed_said(x)} ({when(x[1])})" for x in shown) + \
                (f", and {more} more" if more else "")

        # ------------------------------------------------------------------------------ F4: between you
        def between_want(self, h, o, tick, idx):
            """The pair's sentence as the log has it: their transfers on the later of today and yesterday that saw
            any, the latest two with their time, then how many more; or "" for none."""
            day = tick // TPD
            moved = self.ledger.between(h, o, idx, since=max(0, day - 1) * TPD)
            if not moved:
                return ""
            last = moved[-1][1] // TPD
            moved = [x for x in moved if x[1] // TPD == last]
            return (f"{'Today' if last == day else 'Yesterday'} between you: {self.items_said(moved, clock)}; "
                    "nothing else changed hands.")

        def between_peel(self, h, o, text, ctx, presence=True):
            """Read the pair's 'between you' sentence in `text` (or its absence, where `presence`) and take it out."""
            m = self.rx.between.search(text)
            want = self.between_want(h, o, ctx["tick"], ctx["idx"]) if o is not None else ""
            if m is None:
                if want and presence:
                    self.bad("between", "missing", text[:200], ctx, f"log: {want}")
                elif presence and o is not None:
                    self.ok("between")
                return text
            got = m.group(0)
            self.cov["between/said"] += 1
            self.cov["between/more"] += ", and " in m.group("items")
            if o is None:
                self.bad("between", "about_nobody", got, ctx, "said beside no one it can be about")
            elif got == want:
                self.ok("between")
            elif not want:
                self.bad("between", "no_transfer", got, ctx, "the log has nothing between them then")
            elif got.split(" between you:")[0] != want.split(" between you:")[0]:
                self.bad("between", "day", got, ctx, f"log: {want}")
            else:
                self.bad("between", "items", got, ctx, f"log: {want}")
            return cut_out(text, m.start(), m.end())

        # ------------------------------------------------------------------------------ F3a: since then
        def since_want(self, h, who, after, tick, before):
            moved = self.ledger.between(h, who, before, after=after)
            return ("; since then: " + self.items_said(moved, lambda t: when_words(t, tick))) if moved else ""

        def since_check(self, h, who, said, line, ctx, where, do=None, also_before=None):
            """An aim's 'since then' against the transfers between the two after the life event that set it."""
            held = next((x for x in self.log.aims.get(h, []) if x["who"] == who and (do is None or x["do"] == do)),
                        None) if who is not None else None
            if held is None:
                if said:
                    self.bad("since", "no_aim", line[:240], ctx, f"held: {self.log.aims.get(h, [])}")
                return
            self.cov[f"since/{where}"] += 1
            self.cov[f"since/{where}_said"] += bool(said)
            want = self.since_want(h, who, held["event"], ctx["tick"], ctx["idx"])
            if said == want:
                return self.ok("since")
            if also_before is not None and said == self.since_want(h, who, held["event"], ctx["tick"], also_before):
                return self.bad("since", "stale", line[:240], ctx, f"log now: {want or 'nothing'}")
            self.bad("since", "missing" if not said else "stray" if not want else "differs", line[:240], ctx,
                     f"log: {want or 'nothing'}")

        def meaning(self, h, kind, body, ctx):
            """ "# What I mean to do", each aim's 'since then' read and peeled (F3a), then the sealed block rule."""
            out = []
            for ln in body.split("\n"):
                m = self.rx.aim_line.match(ln)
                if m is None:
                    out.append(ln)
                    continue
                self.since_check(h, self.log.ids[m.group("n")], m.group("since") or "", ln, ctx, "block",
                                 do=m.group("do"))
                out.append(ln[:m.start("since")] if m.group("since") else ln)
            return super().meaning(h, kind, "\n".join(out), ctx)

        # ------------------------------------------------------------------------------ the answer's tail
        def tail(self, h, kind, body, ctx):
            body = self.answer_to_peel(h, body, ctx)
            self.here_fact(h, body, ctx)
            if kind == "answer":
                self.typed_paid(h, body, ctx)
                self.promise_refusal(h, body, ctx)
            else:
                self.answer_only_strays(kind, body, ctx)
            if kind in ("answer", "decide"):
                m = self.rx.speaker.search(body)
                sp = self.log.ids[m.group("s")] if m else None
                body = self.between_peel(h, sp, body, ctx, presence=kind == "answer" and sp is not None)
            elif kind != "turn" and self.rx.between.search(body):  # a turn's own are its ledger lines' (life)
                self.bad("between", "stray", self.rx.between.search(body).group(0), ctx, f"in a {kind} prompt")
            if kind == "heard":
                body = self.heard_peel(h, body, ctx)
            body = self.unheld_peel(body)
            return super().tail(h, kind, body, ctx)

        def answer_only_strays(self, kind, body, ctx):
            """B1: owners that are checked only inside answers (unheld_note, promise_refusal, typed_paid) must never
            pass silently in any other prompt kind."""
            for ln in body.split("\n"):
                for s in sentences(ln):
                    own = owner_of("now", self.shape_of(s))
                    if own in ("unheld_note", "promise_refusal", "typed_paid"):
                        self.bad(own, "not_answer", s[:240], ctx, f"in a {kind} prompt")

        def here_fact(self, h, body, ctx):
            """ " N is here." (sim_claims.HERE_FACT, met-truth: an answer's tail, of one its line names): N is at the
            holder's place at the tick (the view's present, Sim._occupancy) and the holder has never met N face to
            face (of one it has met it says "You know N."). The sealed rule (know/*) holds it to the situation's Here
            list and reads it on."""
            live, L = self.live, self.log
            if live is None or " is here." not in body:
                return
            a = live.state["agents"][h]
            occ = getattr(live, "_occupancy", {}) or {}
            present = {o for o in occ.get(a["place"], []) if o != h} if a["place"] is not None else set()
            for m in self.rx.here_fact.finditer(body):
                key = (h, ctx["tick"], ctx["idx"], "here_fact", m.group(0))
                if key in self.seen:
                    continue
                self.seen.add(key)
                x = L.ids[m.group("x")]
                self.cov["here/fact"] += 1
                if x not in present:
                    self.bad("here", "fact_not_here", m.group(0), ctx,
                             f"state: they are at {live.state['agents'][x]['place']}, the holder at {a['place']}")
                elif L.met(h, x, ctx["idx"]):
                    self.bad("here", "fact_met", m.group(0), ctx, "met face to face (said: 'You know X.')")
                else:
                    self.ok("here")

        def unheld_peel(self, body):
            """Engine 155's words for a promise that held nothing within the hour (sim_twoway.TW_UNHELD, " That visit or
            promise with X holds nothing (WHY); do not agree or promise to meet or bring anything."), said as the
            sealed two-way rule knows them (" What X just promised you holds nothing: WHY."), which reads each against
            the log's `unheld` and wants every one within the hour said (tw/unheld_not_in_log, tw/unheld_missing)."""
            def old(m):
                self.cov["tw/unheld_e155"] += 1
                return f" What {m.group('x')} just promised you holds nothing: {m.group('why')}."
            return re.sub(rf" That visit or promise with (?P<x>{self.NM}) holds nothing \((?P<why>[^()]+)\); do not agree "
                          r"or promise to meet or bring anything\.", old, body)

        def answer_to_peel(self, h, body, ctx):
            """ "You answer NAME now." (Engine 146 on): the one answered is the one whose line or offer it is."""
            m = self.rx.answer_to.search(body)
            if m is None:
                return body
            sp = self.rx.speaker.search(body)
            if sp is not None and sp.group("s") != m.group("x"):
                self.bad("feel", "answer_who", m.group(0).strip(), ctx, f"the line is {sp.group('s')}'s")
            return body[:m.start()] + " You answer them now." + body[m.end():]

        def feel_gate(self, h, body, ctx):
            """The gate's "Nothing changes hands in this talk." (Sim._request's answer tail), by the branch the
            engine took for the answer: a reply that may settle what is owed now (declare's `settle`) is told no such
            sentence (gate_settle); a line the engine couldn't hold (the listener's occasion: G-b) is told it with its
            note, whatever the line was read as (gate_unheld); any other line is the sealed rule's (plain talk, by its
            reading), with the reading Typed._plain_line takes of it in a unified world (G-a: UnifiedHands)."""
            body = self.answer_to_peel(h, body, ctx)
            if self.check_settle_schema(h, ctx):
                return self.gate_settle(h, body, ctx)
            occ = self.gate_occasion(h, body)
            if occ is not None:
                return self.gate_unheld(h, body, ctx, *occ)
            body = self.unheld_note(h, body, ctx, "")
            L, gate = self.log, self.tw_gate_peel(body)
            if not L.unified:
                r = super().feel_gate(h, gate, ctx)
                self.gate_repeated(h, gate, ctx)
                return r
            before = self.gate_before(h, ctx)
            if before is not None:  # a branch before the plain one: its tail has no gate sentence, whatever the reading
                self.cov[f"feel/gate_before_{before}"] += 1
                if B.FEEL_NOTHING in gate:
                    return self.bad("feel", "gate_unread", B.FEEL_NOTHING, ctx, f"the answer is its {before}'s, which "
                                    "says no such thing")
                return self.ok("feel")
            hands, L.hands = L.hands, UnifiedHands(self, h, ctx["idx"], L.hands)
            try:
                r = super().feel_gate(h, gate, ctx)
                self.gate_repeated(h, gate, ctx)
            finally:
                L.hands = hands
            return r

        def tw_gate_peel(self, body):
            """The tail's lines for a promise that held nothing within the hour (_tw_unheld_said, in the plain
            branch's ledger where the world says back), as the engine says them or as unheld_peel gives them to the
            sealed two-way rule, which reads them: out of the gate's view, whose ledger forms are _ledger_said's."""
            return re.sub(rf" (?:That visit or promise with {self.NM} holds nothing \([^()]+\); do not agree or "
                          rf"promise to meet or bring anything|What {self.NM} just promised you holds nothing: "
                          rf"[^.]+)\.", "", body)

        # ------------------------------------------------------------------------------ G-a: a unified world's readings
        def unified_reading(self, h, sid, i):
            """G-a: the reading of line `sid` that Typed._plain_line takes for listener `h` before event `i` in a
            unified world (talk `acts` and `sayback`), as (event, plain), or None where it takes a `hands` reading
            or none (the sealed rule reads those). The latest of the line's mind_hands, mind_interpret at
            INTERPRET_LINE (another attempt is no reading of the line) and mind_yesno by `h`: an interpret is plain
            read as chat, tells or answers, or as a price inquiry (sim_talk.is_price_inquiry); a yesno read
            "neither"."""
            L, W = self.log, self.words
            if not (L.unified and L.talk_hands):
                return None
            last = None
            for r in L.readings.get(sid, ()):
                if r.id >= i:
                    break
                if r.actor == h and not (r.kind == "mind_interpret" and r.data.get("attempt") != W.line):
                    last = r
            if last is None or last.kind == "mind_hands":
                return None
            if last.kind == "mind_yesno":
                plain = last.data.get("read") == W.neither
            else:
                rd = last.data.get("read") or {}
                plain = rd.get("act") in ("chat", "tells", "answers") or W.inquiry(
                    rd, (L.ev[sid].data.get("text") or "") if 0 <= sid < len(L.ev) else "")
            self.cov["feel/gate_unified" if plain else "feel/gate_unified_not_plain"] += 1
            return last, plain

        def gate_before(self, h, ctx):
            """G-a: the branch Sim._request takes for this answer before the plain one, where its occasion or the
            line's readings take one: an asked visit, a delivery's yes or no, a dialogue deal, a talk move, or a gift
            the line made now (a reading of it by the listener that typed_gift reads: Typed._gift_line's, in a typed
            world). None where the plain branch is the one reached (or no request is in hand)."""
            occ, parents = self.answer_occasion(h)
            if self.request_now is None:
                return None
            for k in ("come_asked", "bring", "dialogue_deal", "move"):
                if occ.get(k):
                    return k
            line = parents[0] if parents else None
            if self.log.talk_typed and line is not None and any(
                    r.actor == h and r.id < ctx["idx"] and self.words.gift(r) for r in self.log.readings.get(line, ())):
                return "gift"
            return None

        def gate_lines(self, h, body, ctx):
            """The lines the sealed gate takes the quoted one to be (said by the quoted speaker to `h` in reach, its
            words as quoted), each with its reading read as plain talk or not (UnifiedHands in a unified world)."""
            L, i, t = self.log, ctx["idx"], ctx["tick"]
            m = re.search(rf"(?:^| )(?P<s>{self.NM}) said to you: \"(?P<q>.*?)\"(?:, and |\.)", body, re.S)
            if not m:
                return None, []
            sp, q = L.ids[m.group("s")], m.group("q")
            lines = [e for e in (L.ev[j] for j in L.party.get(sp, ()) if j < i) if e.kind == "said"
                     and e.data.get("with") == h and e.tick >= t - 2 * B.LIFE_OCCASION
                     and e.data.get("text", "").replace('"', "'")[:len(q)] == q]
            hands = UnifiedHands(self, h, i, L.hands) if L.unified else L.hands
            return m, [(e, any(r.id < i and r.actor == h and (r.data.get("read") or {}).get("act") in B.FEEL_PLAIN
                               for r in hands.get(e.id, ()))) for e in lines]

        # ------------------------------------------------------------------------------ G-b: what couldn't be held
        def settle_want(self, h):
            """What declare['settle'] offered on this answer (e.g. '1 food'), or None."""
            now = self.request_now
            if now is not None and now[0] == h and now[1] == "answer":
                return (now[2].get("declare") or {}).get("settle")
            return None

        def check_settle_schema(self, h, ctx):
            """B3: decide whether settle is offered from the request's declare['settle'] and live world state (never
            from prompt text alone), and report schema/meaning mismatches in both directions."""
            prompt = ctx.get("prompt") or self.prompt_now or ""
            has_field = '"settle":"no|yes"' in prompt
            m_mean = re.search(r'"settle":"yes" hands over the (?P<what>[^.;"]+?) you owe them right now;', prompt)
            now = self.request_now
            if now is not None and now[0] == h and now[1] == "answer":
                want = self.settle_want(h)
                if want:
                    if self.live is not None:
                        sp_id = self.answer_occasion(h)[0].get("who")
                        if type(sp_id) is int and 0 <= sp_id < len(self.live.state["agents"]):
                            sp, a = self.live.state["agents"][sp_id], self.live.state["agents"][h]
                            w = self.live._settle_what(a, sp_id)
                            if sp["asleep"] or not self.live._owes(a, sp_id) or w is None \
                                    or not self.live._has(a, w) or self.offer_side(w) != want:
                                self.bad("feel", "gate_settle_state", str(want), ctx,
                                         f"world settle: {self.offer_side(w) if w else None}")
                    if not has_field:
                        self.bad("feel", "gate_settle_missing", str(want), ctx,
                                 "declare offered settle, missing from schema")
                    elif m_mean is None or m_mean.group("what") != want:
                        self.bad("feel", "gate_settle_what",
                                 m_mean.group(0) if m_mean else "(missing settle meaning)", ctx, f"declare: {want}")
                    return True
                if has_field or m_mean:
                    self.bad("feel", "gate_settle_stray", '"settle":"no|yes"' if has_field else m_mean.group(0), ctx,
                             "declare offered no settle")
                return False
            return has_field

        def gate_settle(self, h, body, ctx):
            self.cov["feel/gate_settle"] += 1
            body = self.unheld_note(h, body, ctx, "")
            if B.FEEL_NOTHING in body:
                return self.bad("feel", "gate_settle", B.FEEL_NOTHING, ctx,
                                "the reply may settle what they owe now (declare: settle), and is told no such thing")
            return self.ok("feel")

        def answer_occasion(self, h):
            """The occasion an answer of `h`'s is asked on, with the request's parents (its line first): the view
            Sim._request builds the prompt from, which Hooks holds while the request is made (Sim._maybe_deliberate
            takes the listener's own occasion before it asks); else, with no request in hand, the listener's live
            occasion and the events it names."""
            now = self.request_now
            if now is not None and now[0] == h and now[1] == "answer":
                return now[2].get("occasion") or {}, now[3]
            occ = (self.live.state["agents"][h].get("occasion") or {}) if self.live is not None else {}
            return occ, [occ[k] for k in ("event", "decision", "unheld_event", "settle_ask") if type(occ.get(k)) is int]

        def gate_occasion(self, h, body):
            """G-b: the occasion of the answer where it holds what the engine couldn't hold, in the order
            Sim._request reads it (a keyed offer and an asked visit first, each a tail with no gate sentence): a
            delivery it couldn't promise (`bring` "unheld", BRING_UNHELD), a line that held nothing (`unheld`,
            UNHELD_ANSWER by the reason) or an ask to settle (`settle_ask`, no note), as (what, the reason, the
            `unheld` event the request cites, the note the answer is told); None for any other answer."""
            L = self.log
            m = re.search(rf"(?:^| )(?P<s>{self.NM}) said to you: \"", body)
            if m is None:
                return None
            occ, parents = self.answer_occasion(h)
            if occ.get("why") != "spoken" or occ.get("who") != L.ids.get(m.group("s")) or occ.get("offer") \
                    or "come_asked" in occ:
                return None
            line = parents[0] if parents else None
            u = next((L.ev[p] for p in parents[1:] if type(p) is int and 0 <= p < len(L.ev) and L.ev[p].kind == "unheld"
                      and L.ev[p].data.get("line") == line), None)
            if occ.get("bring") == "unheld":
                return "bring", None, u, self.words.bring
            if "unheld" in occ:
                return "unheld", occ["unheld"], u, self.words.unheld.get(occ["unheld"], "")
            if "settle_ask" in occ:
                return "settle_ask", None, occ["settle_ask"], ""
            return None

        def gate_unheld(self, h, body, ctx, what, why, u, note):
            """G-b: an answer to a line the engine couldn't hold is told the gate's sentence whatever the line was read
            as (feel/gate_missing), after the note its occasion names (unheld_note), and the rest of its tail is the
            sealed gate's: "You answer them now." and only the ledger's lines between (feel/gate_extra). The request
            cites the log's `unheld` event of that line, to the listener, for that reason (feel/gate_occasion)."""
            self.cov["feel/gate_unheld"] += 1
            self.cov[f"feel/gate_unheld_{what}"] += 1
            if what != "settle_ask" and (u is None or u.data.get("to") != h or why is not None
                                         and u.data.get("why") != why):
                return self.bad("feel", "gate_occasion", what, ctx, f"the request cites no unheld line to them for "
                                f"{why or what} ({u.data if u is not None else 'none'})")
            body = self.tw_gate_peel(self.unheld_note(h, body, ctx, note))
            if B.FEEL_NOTHING not in body:
                return self.bad("feel", "gate_missing", what, ctx, "the engine couldn't hold that line: the answer is "
                                "told nothing changes hands, whatever the line was read as")
            if " You answer them now." not in body:
                return self.bad("feel", "gate_extra", B.FEEL_NOTHING, ctx, "no 'You answer them now.'")
            mid = body.split(" You answer them now.", 1)[1].split(" " + B.FEEL_NOTHING, 1)[0]
            m = re.search(rf"(?:^| )(?P<s>{self.NM}) said to you: \"", body)
            n = re.escape(m.group("s"))
            forms = (rf"{n} owes you .+?\.", rf"You owe {n} .+?\.", rf"{n} promised to come and find you .+?\.",
                     rf"You promised to come and find {n} .+?\.", rf"{n} promised you .+? and has not handed it over\.",
                     rf"{n} promised you .+? and still owes you .+? of it\.",
                     rf"You promised {n} .+? and still owe them .+? of it\.",
                     rf"{n} promised to come and find you, and did not\.",
                     rf"You promised {n} .+? and have not handed it over\.",
                     rf"You promised to come and find {n}, and did not\.",
                     rf"Open promises between you and {n}: none\.")
            if not re.fullmatch(rf"(?: (?:{'|'.join(forms)}))*", mid):  # the sealed gate's forms (_ledger_said's)
                return self.bad("feel", "gate_extra", mid[:300], ctx)
            return self.ok("feel")

        # ------------------------------------------------------------------------------ G-c: the note, a payment
        def unheld_note(self, h, body, ctx, want):
            """G-c: the note an answer is told before the gate's sentence where the engine couldn't hold what a line
            asked: `want`, the one its occasion names (UNHELD_ANSWER by the logged reason, BRING_UNHELD for a
            delivery), said (unheld_note/dropped) and no other in its place (unheld_note/swapped); and none where the
            occasion holds none (unheld_note/stray). Any extra or partial unheld-note sentence left over after
            removing the expected note is reported too (B1). The body comes back without it."""
            notes = self.words.notes
            got = next((x for x in notes if x in body), None)
            if want:
                if want in body:
                    self.ok("unheld_note")
                    self.cov[f"unheld_note/{'bring' if want == self.words.bring else 'unheld'}"] += 1
                    rem = body.replace(want, "", 1)
                elif got is not None:
                    self.bad("unheld_note", "swapped", got.strip()[:200], ctx, f"the occasion's: {want.strip()[:120]}")
                    rem = body.replace(got, "", 1)
                else:
                    self.bad("unheld_note", "dropped", want.strip()[:200], ctx, "the occasion holds a line the engine "
                             "couldn't hold")
                    rem = body
            elif got is not None:
                self.bad("unheld_note", "stray", got.strip()[:200], ctx, "no occasion holds a line the engine couldn't "
                         "hold")
                rem = body.replace(got, "", 1)
            else:
                rem = body
            for ln in rem.split("\n"):
                for s in sentences(ln):
                    if owner_of("now", self.shape_of(s)) == "unheld_note":
                        self.bad("unheld_note", "stray" if not want else "extra", s[:240], ctx,
                                 "extra or partial unheld-note sentence")
            return rem

        def paid_said(self, rid):
            """What receipt `rid` paid toward a debt, as Typed._paid_said words it, read from the log: a give paid
            toward a clause (its `toward`) or a settle that kept or mended one; how much, of which clause's goods
            (the contract's terms), what is still owed of them after it, whether it paid them whole at once, and what
            past it was a gift. None for a settle of no goods."""
            L, side = self.log, self.offer_side
            give = {"give_food": "food", "give_coin": "coin"}  # contracts.GIVE_GOOD

            def left(terms, paid):
                out = dict(terms)
                for x in paid:
                    d = L.ev[x].data
                    out[give[d["action"]]] = out.get(give[d["action"]], 0) - d["pays"]
                return {k: v for k, v in out.items() if v}
            r = L.ev[rid]
            d = r.data
            if d.get("action") == "settle":
                word = next((L.ev[p] for p in r.parents[1:] if type(p) is int and L.ev[p].kind in ("kept", "mended")),
                            None)
                if word is None:
                    return None
                cid, ci = word.data["contract"], word.data["clause"]
                terms = L.ev[cid].data["clauses"][ci]["what"]
                earlier = list(word.data.get("payments", []))
                pays, still, extra = left(terms, earlier), {}, 0
            elif d.get("why") == "paid" and d.get("action") in give \
                    and isinstance(d.get("toward"), list) and len(d["toward"]) == 2:
                g = give[d["action"]]
                cid, ci = d["toward"]
                terms = L.ev[cid].data["clauses"][ci]["what"]
                earlier = [x for x in L.toward.get((cid, ci), ()) if x < rid]
                pays, still, extra = {g: d["pays"]}, left(terms, [*earlier, rid]), d[g] - d["pays"]
            else:
                return None
            if not pays:
                return None
            return {"pays": side(pays), "of": side(terms), "still": side(still) if still else "",
                    "whole": not earlier and not still, "extra": side({give[d["action"]]: extra}) if extra > 0 else ""}

        def line_paid_receipt(self, h, sp, sid, i):
            """B2: the debt-payment receipt behind answered line `sid` (from `sp` to `h`), mirroring
            Typed._gift_line and _tapped_paid in asiimov/sim_typed.py:283-330. Returns (receipt_id, tapped)."""
            L, W = self.log, self.words
            if sid is None or not L.talk_typed or not (0 <= sid < len(L.ev)):
                return None, False
            m = next((e for e in reversed(L.readings.get(sid, ()))
                      if e.id < i and e.actor == h and W.gift(e)), None)
            if m is None:
                return None, False
            what, _count = W.gift(m)
            r = next((e for e in L.ev[m.id + 1:i] if e.kind == "receipt" and e.parents[:1] == [m.id]), None)
            if r is not None:
                return (r.id, False) if r.data.get("ok") else (None, False)
            tapped_goods = m.data.get("tapped") or ()
            if (what not in W.gives and what not in tapped_goods) or any(
                    e.kind == "unheld" and m.id in e.parents for e in L.ev[m.id + 1:i]):
                return None, False
            if what not in tapped_goods:
                return None, False
            tick = L.ev[sid].tick
            for j in range(sid - 1, -1, -1):
                e = L.ev[j]
                if e.tick <= tick - W.ask_wait:
                    break
                if e.kind != "receipt" or e.actor != sp or e.data.get("to") != h or not e.data.get("ok"):
                    continue
                if e.data.get("action") == "agree":
                    return None, False
                if e.data.get("action") in (W.gives.get(what), "settle") and e.parents \
                        and type(e.parents[0]) is int and 0 <= e.parents[0] < len(L.ev) \
                        and L.ev[e.parents[0]].kind == "act":
                    return e.id, True
            return None, False

        def typed_paid(self, h, body, ctx):
            """G-c / B1 / B2: a typed payment's line (sim_typed.gift_said, Typed._paid_said) must name the answered
            line's speaker and match that line's own gift receipt (or tap within ASK_WAIT_TICKS); extra payment lines
            and unparsed/lone typed_paid-owned sentences are reported."""
            L, i = self.log, ctx["idx"]
            ms = list(self.rx.paid.finditer(body))
            for em in ms[1:]:
                key = (h, ctx["tick"], i, "typed_paid_extra", em.group(0))
                if key not in self.seen:
                    self.seen.add(key)
                    self.bad("typed_paid", "extra", em.group(0).strip(), ctx, "more than one payment line")
            rem = self.rx.paid.sub("", body)
            for ln in rem.split("\n"):
                for s in sentences(ln):
                    if owner_of("now", self.shape_of(s)) == "typed_paid":
                        key = (h, ctx["tick"], i, "typed_paid_stray", s)
                        if key not in self.seen:
                            self.seen.add(key)
                            self.bad("typed_paid", "stray", s[:240], ctx, "unattached or unparsed payment sentence")
            if not ms:
                return
            occ, parents = self.answer_occasion(h)
            sp = occ.get("who") if occ.get("why") == "spoken" else None
            if sp is None:
                msp = self.rx.speaker.search(body)
                sp = L.ids.get(msp.group("s")) if msp else None
            sid = parents[0] if (parents and type(parents[0]) is int and 0 <= parents[0] < len(L.ev)
                                 and L.ev[parents[0]].kind == "said") else None
            if self.request_now is None and sid is None:
                _, gl = self.gate_lines(h, body, ctx)
                sid = gl[-1][0].id if gl else None
            m = ms[0]
            key = (h, ctx["tick"], i, "typed_paid", m.group(0))
            if key in self.seen:
                return
            self.seen.add(key)
            x, line = L.ids.get(m.group("x")), m.group(0).strip()
            if sp is None or x != sp:
                self.bad("typed_paid", "who", line, ctx,
                         f"speaker is {L.names.get(sp) if sp is not None else 'none'}, not {m.group('x')}")
                return
            rid, tapped = self.line_paid_receipt(h, sp, sid, i)
            want = self.paid_said(rid) if rid is not None else None
            if want is None:
                self.bad("typed_paid", "no_payment", line, ctx, "the answered line made no payment toward a debt")
                return
            form = "whole" if want["whole"] else "still" if want["still"] else "last"
            said = "whole" if m.group("whole") else "still" if m.group("still") else "last"
            self.cov[f"typed_paid/{form}"] += 1
            if said != form:
                self.bad("typed_paid", "form", line, ctx, f"log: {form} (receipt {rid})")
            elif form != "whole" and m.group("pays") != want["pays"]:
                self.bad("typed_paid", "pays", line, ctx, f"log: paid {want['pays']} (receipt {rid})")
            elif (m.group("whole") or m.group("of") or m.group("last")) != want["of"]:
                self.bad("typed_paid", "of", line, ctx, f"log: toward the {want['of']}")
            elif form == "still" and m.group("still") != want["still"]:
                self.bad("typed_paid", "still", line, ctx, f"log: they still owe {want['still']}")
            elif (m.group("extra") or "") != want["extra"]:
                self.bad("typed_paid", "extra", line, ctx, f"log: past it, {want['extra'] or 'nothing'} a gift")
            elif (m.group("did") == "has just paid you") != tapped or bool(m.group("wnow") or m.group("pnow")) \
                    == tapped:
                self.bad("typed_paid", "tapped", line, ctx, f"log: {'a chip' if tapped else 'their words'} paid it")
            else:
                self.ok("typed_paid")

        # ------------------------------------------------------------------------------ contracts.py:747: a refusal
        def promise_refusal(self, h, body, ctx):
            """Contracts._promise_choice's refusal: an offer with a promise in it (its occasion's `later`) is told "You
            can't agree to this, as R." (or "...now.") and "Tell them no." where, and only where, the world withholds
            it at the prompt, as Sim._request asks (Deals._offer_limit, then Contracts._later_limit: read-only), R
            the reason's words (LATER_WHY, else OFFER_WHY; none: "now"); missing, a reason swapped or a stray one.
            Extra or incomplete refusal sentences are reported too (B1)."""
            live, W = self.live, self.words
            ms = list(self.rx.refusal.finditer(body))
            key = (h, ctx["tick"], ctx["idx"], "promise_refusal", body)
            if key in self.seen:
                return
            self.seen.add(key)
            for em in ms[1:]:
                self.bad("promise_refusal", "extra", em.group(0).strip(), ctx, "more than one refusal sentence")
            rem = self.rx.refusal.sub("", body)
            for ln in rem.split("\n"):
                for s in sentences(ln):
                    if owner_of("now", self.shape_of(s)) == "promise_refusal":
                        self.bad("promise_refusal", "stray", s[:240], ctx, "incomplete or unparsed refusal sentence")
            if live is None:
                return
            m = ms[0] if ms else None
            occ = self.answer_occasion(h)[0]
            off = occ.get("offer") if occ.get("why") == "spoken" else None
            if not (off and off.get("later")):
                if m:
                    self.bad("promise_refusal", "stray", m.group(0).strip(), ctx,
                             "no offer with a promise in it stands")
                return
            ag = live.state["agents"]
            sp, a = ag[occ["who"]], ag[h]
            why = live._offer_limit(sp, a, off["gives"], off["gets"])
            if why is None:
                why = live._later_limit(sp, a, off["later"])
            self.cov[f"promise_refusal/{'none' if why is None else why.replace(' ', '_')}"] += 1
            if why is None:
                if m:
                    return self.bad("promise_refusal", "stray", m.group(0).strip(), ctx, "the world withholds nothing")
                return self.ok("promise_refusal")
            reason = W.later_why.get(why) or W.offer_why.get(why)
            want = (f" You can't agree to this, as {reason}." if reason else " You can't agree to this now.") \
                + " Tell them no."
            if m is None:
                return self.bad("promise_refusal", "missing", want.strip(), ctx, f"the world withholds it: {why}")
            if m.group(0) != want:
                return self.bad("promise_refusal", "reason", m.group(0).strip(), ctx, f"world: {why} ({reason})")
            return self.ok("promise_refusal")

        def gate_repeated(self, h, body, ctx):
            """The gate's "Nothing changes hands in this talk." where the line answered was said more than once in
            reach: the sealed rule wants the sentence only where one line can be the one answered, and a mind that
            says one line many times (the fake model's "Here, take 3 coin", up to 11 times) left its absence unread.
            Where every line it can be was read as plain talk before, the sentence is owed whichever it is
            (Typed._plain_line), so its absence is feel/gate_missing, as the sealed rule has it for one line."""
            L, i, t = self.log, ctx["idx"], ctx["tick"]
            if B.FEEL_NOTHING in body or not L.talk_hands or not (self.feeler(h) or B.plain_all()):
                return
            m = re.search(rf"(?:^| )(?P<s>{self.NM}) said to you: \"(?P<q>.*?)\"(?:, and |\.)", body, re.S)
            if not m:
                return
            sp, q = L.ids[m.group("s")], m.group("q")
            lines = [e for e in (L.ev[j] for j in L.party.get(sp, ()) if j < i) if e.kind == "said"
                     and e.data.get("with") == h and e.tick >= t - 2 * B.LIFE_OCCASION
                     and e.data.get("text", "").replace('"', "'")[:len(q)] == q]
            if len(lines) < 2:
                return  # one line: the sealed rule's own
            self.cov["feel/gate_repeated"] += 1
            if all(any(r.id < i and r.actor == h and (r.data.get("read") or {}).get("act") in B.FEEL_PLAIN
                       for r in L.hands.get(e.id, ())) for e in lines):
                self.bad("feel", "gate_missing", m.group(0)[:200], ctx,
                         f"each of the {len(lines)} lines it can answer was read as plain talk")

        # ------------------------------------------------------------------------------ F6: heard this already
        def heard_peel(self, h, body, ctx):
            """ " You heard this already, from X WHEN.": X passed this claim to the listener before this telling,
            aloud (a voiced pass in reach) or in the talk or told the held claim came in, at a time WHEN names; and
            where a voiced pass came before, the sentence is there."""
            L, i, t = self.log, ctx["idx"], ctx["tick"]
            f = self.heard_facts(h, body, i)
            m = self.rx.heard.search(body)
            if f is None:
                if m:
                    self.bad("heard", "no_telling", m.group(0).strip(), ctx, "no voiced pass to answer")
                    return cut_out(body, m.start(), m.end())
                return body
            spoken, came = f.spoken, f.came
            self.cov["heard/after_line"] += f.after_line
            self.cov["heard/turns"] += 1
            if m is None:
                if spoken:
                    self.bad("heard", "missing", body[:200], ctx, f"spoken before by {sorted({L.names[x] for x, _ in spoken})}")
                else:
                    self.ok("heard")
                return body
            x, when = L.ids[m.group("x")], m.group("when")
            ok = [(y, tk) for y, tk in spoken + came if y == x and heard_when(tk, t) == when]
            self.cov["heard/said"] += 1
            if ok:
                self.ok("heard")
                at = {y for y, tk in spoken + came if heard_when(tk, t) == when}
                if len(at) > 1:  # A5: two tellers at one time, both true
                    self.cov["heard/tie"] += 1
                    self.note_info("heard_tie", m.group(0).strip(), ctx, f"tellers then: {sorted(L.names[y] for y in at)}")
            elif any(y == x for y, _ in spoken + came):
                self.bad("heard", "when", m.group(0).strip(), ctx,
                         f"{m.group('x')} told it {sorted({heard_when(tk, t) for y, tk in spoken + came if y == x})}")
            else:
                self.bad("heard", "no_pass", m.group(0).strip(), ctx,
                         f"told by {sorted({L.names[y] for y, _ in spoken + came})}")
            return cut_out(body, m.start(), m.end())

        def heard_facts(self, h, body, i):
            """The tellings a heard turn's "heard this already" may name, or None where it answers no voiced pass:
            a spoken pass before the line answered (sim_voice.heard_before reads up to it), and a claim the listener
            holds from a talk or told other than this telling's (the voiced line's parents[1]) by the answer's time
            (heard_again reads the claim as held then: a later talk of the same two, after the line, is one)."""
            L = self.log
            my = re.search(rf" (?P<y>{self.NM}) just said to you: \"", body)
            vs = [(v, o) for v, o in L.voiced.get((L.ids[my.group("y")], h), []) if v < i] if my else []
            if not vs:
                return None
            v, o = vs[-1]
            par = L.ev[v].parents
            told_in = par[1] if len(par) > 1 else None
            spoken = [(x, L.ev[w].tick) for (x, hh), ws in L.voiced.items() if hh == h
                      for w, oo in ws if oo == o and w < v and not L.ev[w].data.get("apart")]
            got = [(eid, y) for (eid, oo, hops, y, relay) in L.recv.get(h, ())
                   if oo == o and eid < i and eid != told_in and hops]
            return SimpleNamespace(v=v, o=o, told_in=told_in, spoken=spoken,
                                   came=[(y, L.ev[eid].tick) for eid, y in got],
                                   after_line=any(eid > v for eid, _ in got))

        # ------------------------------------------------------------------------------ the claim's quote
        def cut_ok(self, q, text, hops):
            """A quote cut at a sentence's end (claims.cut's CLEAN_CUT: a whole sentence within budget, no CUT
            mark) is the line's own start, as a word-boundary cut with its mark is."""
            if super().cut_ok(q, text, hops):
                return True
            base = text.replace('"', "'")
            return bool(q) and q[-1] in ".!?" and base.startswith(q) and (len(base) == len(q) or base[len(q)] == " ")

        # ------------------------------------------------------------------------------ the feel section
        def feel_one(self, h, kind, lines, ctx, secs):
            """ "About X: ..." of family (Engine 151): "They are your family and you share a home[; you have talked
            on N days]." for X of the holder's family, and only for them; read, then said as the sealed rule knows."""
            if lines and lines[0].startswith("About "):
                L = self.log
                ab = re.match(rf"^About (?P<x>{self.NM}): ", lines[0])
                m = self.rx.kin.search(lines[0])
                if ab is not None:
                    x = L.ids[ab.group("x")]
                    fam = L.family_of.get(x) is not None and L.family_of.get(x) == L.family_of.get(h) and x != h
                    if m is not None:
                        n = 1 if m.group("one") else int(m.group("n")) if m.group("n") else 0
                        if not fam:
                            self.bad("feel", "kin_not_family", lines[0][:200], ctx)
                        else:
                            self.ok("feel")
                        lines = [lines[0][:m.start()] + " " + B.feel_known(n) + lines[0][m.end():]] + list(lines[1:])
                    elif fam:
                        self.bad("feel", "kin_missing", lines[0][:200], ctx, "they are of the holder's family")
            return super().feel_one(h, kind, lines, ctx, secs)

        def feel(self, h, kind, body, ctx, secs):
            body = self.history_peel(h, self.days_ago_peel(h, body, ctx), ctx)
            return super().feel(h, kind, self.lifetime_peel(h, body, ctx), ctx, secs)

        def history_peel(self, h, body, ctx):
            """Living persistence's longer memory of causes (sim_living._feel_move: the latest HISTORY_CAUSES moves
            about a person on its Why line, where a world without persistence keeps CAUSES, the two the sealed rule
            holds): each cause before the latest two read as the sealed rule reads one (the move's words, its time,
            its detail), then taken out, so the sealed rule reads the two it holds."""
            if not (self.stakes.get("living") or {}).get("persistence") or "Why: " not in body:
                return body
            L, i, t = self.log, ctx["idx"], ctx["tick"]
            lines, ab = body.split("\n"), None
            for j, ln in enumerate(lines):
                m = re.match(rf"^About (?P<x>{self.NM}): ", ln)
                if m is not None:
                    ab = m
                if m is not None or not ln.startswith("Why: ") or ab is None:
                    continue
                x, cs = L.ids[ab.group("x")], []
                for e in L.feels.get(h, ()):  # as the sealed rule derives them: one per cited event
                    if e.id < i and e.data["who"] == x and e.data["why"] in B.FEEL_MOOD_WHYS:
                        if not cs or cs[-1].parents != e.parents:
                            cs.append(e)
                cs, text = cs[-HISTORY_CAUSES:], ln[len("Why: "):]
                self.cov["feel/history"] += len(cs) > 2
                for e in cs[:-2]:  # (a detail read up to its own time, not a later cause's)
                    pat = B.FEEL_CAUSE[e.data["why"]].format(w=re.escape(ab.group("x"))) \
                        .replace("(?P<x>.+)", "(?P<x>.+?)")
                    mm = re.match(rf"^{pat} \((?P<when>today at \d\d:\d\d|yesterday|on Day \d+)\); ", text)
                    why = ("log: " + str([(c.data["why"], B.feel_when(c.tick, t)) for c in cs]) if mm is None else
                           f"moved at {B.feel_when(e.tick, t)}" if mm.group("when") != B.feel_when(e.tick, t) else
                           self.feel_detail(e, mm.groupdict().get("x"), x, h))
                    if why:
                        self.bad("feel", "history", ln[:300], ctx, why)
                        break
                    text = text[mm.end():]
                    self.ok("feel")
                lines[j] = "Why: " + text
            return "\n".join(lines)

        @staticmethod
        def days_ago_text(body, tick):
            """A feel block's "(N days ago)" said as the sealed rule says a day: "(on Day D)"."""
            return re.sub(r"\((\d+) days ago\)", lambda m: f"(on Day {tick // TPD - int(m.group(1)) + 1})", body)

        def days_ago_peel(self, h, body, ctx):
            """Living persistence's relative day on a feel cause (sim_living.when_words(relative=True), from
            _feel_block: "(N days ago)" for a cause two days back or more, where a world without persistence says
            "(on Day D)"): read for the stake and the day, then said as the day it names, which the sealed rule reads
            against the cause's time."""
            if " days ago)" not in body:
                return body
            on, nd = bool((self.stakes.get("living") or {}).get("persistence")), ctx["tick"] // TPD

            def day(m):
                n = int(m.group(1))
                if not on or not 2 <= n <= nd:
                    self.bad("feel", "days_ago", m.group(0), ctx, f"persistence {on}, at Day {nd + 1}")
                    return m.group(0)
                self.cov["feel/days_ago"] += 1
                return f"(on Day {nd - n + 1})"
            return re.sub(r"\((\d+) days ago\)", day, body)

        def lifetime_peel(self, h, body, ctx):
            """ "Lifetime from you to X — gifts G, loans L, promises broken K, made good M." and "Lifetime from X to
            you — ..." (living persistence: sim_living._feel_block, own_acts.OwnActs.history): after each "About X:"
            line, the pair's counts in each direction the log holds any of, the holder's own first, as the log has
            them at the prompt (Lifetime); none in a world without persistence. Read, then taken out for the sealed
            rule, which knows no such line."""
            L, i = self.log, ctx["idx"]
            on = bool((self.stakes.get("living") or {}).get("persistence"))
            out, blocks, cur = [], [], None
            for ln in body.split("\n"):
                ab = re.match(rf"^About (?P<x>{self.NM}): ", ln)
                if ab is not None:
                    cur = (L.ids[ab.group("x")], [])
                    blocks.append(cur)
                elif ln.startswith("Lifetime from "):
                    if cur is None:
                        self.bad("lifetime", "about_nobody", ln[:240], ctx, "no About line before it")
                    else:
                        cur[1].append(ln)
                    continue
                out.append(ln)
            for x, got in blocks:
                n = L.names[x]
                want = [s for s in (self.lifetimes.said(h, x, "you", n, i), self.lifetimes.said(x, h, n, "you", i))
                        if s] if on else []
                self.cov["lifetime/blocks"] += 1
                self.cov["lifetime/said"] += len(got)
                self.cov["lifetime/both_ways"] += len(got) == 2
                if got == want:
                    if on:
                        self.ok("lifetime")
                    continue
                sub = "stray" if not on else "unparsed" if any(not self.rx.lifetime.match(g) for g in got) else \
                    "missing" if not got else "order" if sorted(got) == sorted(want) else \
                    "count" if [g.split(" — ")[0] for g in got] == [w.split(" — ")[0] for w in want] else "who"
                self.bad("lifetime", sub, (" | ".join(got) or f"About {n}")[:300], ctx,
                         f"log: {' | '.join(want) or 'nothing between them'}")
            return "\n".join(out)

        # ------------------------------------------------------------------------------ a turn's keep field
        def fields(self, h, kind, body, ctx, now=""):
            self.keep_check(h, kind, body, ctx)
            return super().fields(h, kind, body, ctx, now)

        def keep_check(self, h, kind, body, ctx):
            """ "- keep: yes if you will keep the promise this turn is about, no if you will not." and "keep" in the
            reply's shape (Phase 4 step 1, sim_living.how): in a turn whose trigger the log files about a promise of
            the holder's own (kind "promise": the sealed rule reads that turn's Why against its clause and ask), and
            in no other prompt."""
            lines = body.split("\n")
            field = KEEP_FIELD in lines
            shape = next((ln for ln in lines if ln.startswith("Reply with JSON only: ")), "")
            in_shape = '"keep":"yes|no"' in shape
            key = (h, ctx["tick"], ctx["idx"], kind, "keep", field, in_shape)
            if key in self.seen:
                return
            self.seen.add(key)
            if kind != "turn":
                if field or in_shape:
                    self.bad("keep", "not_a_turn", KEEP_FIELD if field else shape[:200], ctx, f"a {kind} prompt")
                return
            trs = [e for e in self.log.evs(ctx["tick"], ctx["idx"], ("trigger",)) if e.actor == h]
            promise = bool(trs) and trs[-1].data.get("kind") == "promise"
            self.cov["keep/turns"] += 1
            self.cov["keep/promise"] += promise
            if field != promise:
                self.bad("keep", "added" if field else "missing", KEEP_FIELD if field else shape[:200], ctx,
                         f"trigger: {trs[-1].data if trs else None}")
            elif in_shape != field:
                self.bad("keep", "shape", shape[:200], ctx, "the field and the reply's shape differ")
            else:
                self.ok("keep")

        # ------------------------------------------------------------------------------ make work real
        def living(self, h, body, ctx):
            self.economy(h, body, ctx)
            self.here(h, body, ctx)
            self.state_facts(h, body, ctx)
            if ctx.get("kind") == "dawn" and "Food costs " not in body and not B.WORK_RX.search(body):
                self.cov["work/dawn_no_economy"] += 1  # a dawn call says no economy line, for any trade (E151's
                return None  # "Your family:" made the sealed presence rule read it as missing)
            return super().living(h, body, ctx)

        # ------------------------------------------------------------------------------ F5: makers and tithe
        def economy(self, h, body, ctx):
            L, live = self.log, self.live
            if "Food costs " not in body or live is None:
                return
            key = (h, ctx["tick"], "economy", body)
            if key in self.seen:
                return
            self.seen.add(key)
            self.season_check(h, body, ctx)
            self.commission_check(h, body, ctx)
            m = self.rx.makers.search(body)
            want = self.makers_want(h)
            if m is None:
                if want:
                    self.bad("makers", "missing", body[body.find("Food costs "):][:400], ctx, f"state: {want}")
            else:
                self.cov["makers/lines"] += 1
                got = m.group(0).strip()
                if got == want:
                    self.ok("makers")
                else:
                    self.bad("makers", self.makers_why(got, want), got, ctx, f"state: {want or 'no makers'}")
            m = self.rx.tithe.search(body)
            stake = (L.ev[0].data.get("population", {}).get("stakes") or {}).get("tithe")
            payer = L.role.get(h) not in ("child", "elder")
            if m is None:
                if stake and payer:
                    self.bad("tithe", "missing", body[body.find("Food costs "):][:400], ctx, f"stake {stake}")
                return
            self.cov["tithe/lines"] += 1
            if not stake:
                self.bad("tithe", "no_stake", m.group(0).strip(), ctx, "the world has no tithe")
            elif not payer:
                self.bad("tithe", "not_a_payer", m.group(0).strip(), ctx, f"a {L.role.get(h)} pays no tithe")
            elif (int(m.group("r")), int(m.group("f"))) != (stake.get("rate_pct"), stake.get("free")):
                self.bad("tithe", "rate", m.group(0).strip(), ctx, f"stake {stake}")
            else:
                self.ok("tithe")

        def makers_want(self, h):
            """The Makers line from the world's state: each trade that makes a village good, its villagers now,
            the holder first as "you", then by its affinity with them (highest first) and id, two a trade."""
            st = self.live.state
            goods = (st.get("stakes") or {}).get("goods") or {}
            items = goods.get("items") if isinstance(goods, dict) else None
            if not items:
                g = self.live._goods() if hasattr(self.live, "_goods") else None
                items = (g or {}).get("items")
            if not items:
                return ""
            rel = st["agents"][h]["relationships"]
            parts = []
            for role in sorted({row["maker"] for row in items.values()}):
                who = sorted((b for b in st["agents"] if b["role"] == role),
                             key=lambda b: (b["id"] != h, -rel.get(str(b["id"]), {}).get("affinity", 0), b["id"]))
                if not who:
                    continue
                names = ["you" if b["id"] == h else b["name"] for b in who[:MAKERS_SHOWN]]
                more = len(who) - len(names)
                listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + (", " if more else " and ") + names[-1]
                parts.append(f"{role}s ({listed}" + (f" and {more} more" if more else "") + ")")
            return f"Makers: {', '.join(parts)}." if parts else ""

        # ------------------------------------------------------------------------------ F8a: the season
        def stock_share(self, h):
            """Whom a working adult lays in winter meals for (as the harvest day's rule does): itself and its share
            of the family's children and elders, split among the family's workers by id, a remainder one each to the
            lowest ids."""
            fam = self.live.state["families"][self.live.state["agents"][h]["family"]]["members"]
            role = self.log.role
            workers = sorted(x for x in fam if role.get(x) not in ("child", "elder"))
            deps = sum(1 for x in fam if role.get(x) in ("child", "elder"))
            i = workers.index(h)
            return 1 + deps // len(workers) + (1 if i < deps % len(workers) else 0)

        def season_want(self, h, tick):
            """The season's sentence from the year in genesis (the day of the year; the days to the harvest, the
            last day with a yield, and the winter after it; or in winter the days of it left, today's too) and, for
            a working adult, 3 meals a day of that winter for each it lays them in for. None in a world with no year."""
            ys = (self.stakes.get("year") or {}).get("yields")
            if not ys:
                return None
            n, day = len(ys), tick // TPD
            winter = [ys[(day + k) % n] == 0 for k in range(2 * n + 1)]  # from today on
            head = f"Season: day {day % n + 1} of {n} in the year"
            if sum(winter[:n]) in (0, n):
                return head + "."
            if winter[0]:
                left = next(k for k in range(1, n + 1) if not winter[k])  # winter days from today, today's too
                s = head + "; winter: the fields yield nothing today" + \
                    (f" and for {left - 1} more day{'s' if left > 2 else ''}" if left > 1 else "")
                share = "; your share of the household's meals for the rest of the winter is {}."
            else:
                hd = next(k for k in range(n) if winter[k + 1])  # days to the harvest day
                left = next(k for k in range(1, n + 1) if not winter[hd + k]) - 1
                when = "today" if hd == 0 else "tomorrow" if hd == 1 else f"in {hd} days"
                s = head + f"; the harvest is {when}, then {left} day{'s' if left != 1 else ''} of winter " \
                           "(fields yield nothing)"
                share = "; your share of the household's winter meals is {}."
            if self.log.role.get(h) in ("child", "elder"):
                return s + "."
            return s + share.format(3 * left * self.stock_share(h))

        def season_check(self, h, body, ctx):
            """F8a: the economy line's season sentence against the year and the family (season_want); an Engine 157
            economy line in a year world ends with it, an older engine's never does."""
            m = self.rx.season.search(body)
            want = self.season_want(h, ctx["tick"])
            if m is None:
                if want and self.engine >= SEASON_FROM:
                    self.bad("season", "missing", body[body.find("Food costs "):][:400], ctx, f"year: {want}")
                return
            got = m.group("s")
            self.cov["season/" + ("winter" if "; winter: " in got else "harvest" if "harvest" in got else "plain")] += 1
            self.cov["season/share"] += "your share" in got
            if want is None:
                return self.bad("season", "no_year", got, ctx, "the world has no year")
            if got == want:
                return self.ok("season")
            sub = "day" if got.split(";")[0].rstrip(".") != want.split(";")[0].rstrip(".") else \
                "share" if got.split("; your share")[0] == want.split("; your share")[0] else "harvest"
            self.bad("season", sub, got, ctx, f"year: {want}")

        # ------------------------------------------------------------------------------ K3: the market commission
        def commission_check(self, h, body, ctx):
            """K3: "At the market you get C coin for each meal sold while you are at work there; there is no wage." is
            said to a trader, in a world with the market stake, at its commission; there a trader's economy line says
            it where its work is not one of the make-work-real trades (WORK_RX), and never a wage."""
            market, trader = self.stakes.get("market"), self.log.role.get(h) == "trader"
            m = self.rx.commission.search(body)
            if m is not None:
                self.cov["commission/lines"] += 1
                if not market:
                    self.bad("commission", "no_market", m.group(0).strip(), ctx, "the world has no market stake")
                elif not trader:
                    self.bad("commission", "not_a_trader", m.group(0).strip(), ctx, f"a {self.log.role.get(h)}")
                elif int(m.group("c")) != market.get("commission"):
                    self.bad("commission", "rate", m.group(0).strip(), ctx, f"stake {market}")
                else:
                    self.ok("commission")
            elif market and trader and not B.WORK_RX.search(body):
                self.bad("commission", "missing", body[max(0, body.find("Food costs ") - 200):][:400], ctx,
                         f"stake {market}")
            w = self.rx.wage.search(body)
            if w is not None and market and trader:
                self.bad("commission", "wage", w.group(0).strip(), ctx, "a trader under the market stake has no wage")

        def makers_why(self, got, want):
            L = self.log
            for part in re.finditer(r"(?P<role>[a-z]+)s \((?P<list>[^)]*)\)", got):
                role = part.group("role")
                for n in re.findall(self.NM, part.group("list")):
                    if L.role.get(L.ids[n]) != role:
                        return "not_a_maker"
            return "trades" if re.sub(r" \([^)]*\)", "", got) != re.sub(r" \([^)]*\)", "", want) else \
                "count" if re.sub(r"\D+", " ", got) != re.sub(r"\D+", " ", want) else "order"

        # ------------------------------------------------------------------------------ who is here
        def here(self, h, body, ctx):
            """Who the prompt says is here, against who was at the place at the tick's start (the tick's
            perception, Sim._occupancy): a turn's head names the first HERE_SHOWN and says how many more (Engine
            156, HERE_SAID); the situation's Here: names some and says how many it leaves out."""
            live, L = self.live, self.log
            if live is None:
                return
            key = (h, ctx["tick"], "here", body[:600])
            if key in self.seen:
                return
            self.seen.add(key)
            a = live.state["agents"][h]
            occ = getattr(live, "_occupancy", {}) or {}
            present = [o for o in occ.get(a["place"], []) if o != h] if a["place"] is not None else []
            first = body.split("\n")
            life = next((ln for ln in first[:3] if ln.startswith("Here with you: ")), None)
            if life is not None:
                m = self.rx.life_here.match(life)
                listed = [] if m.group("list") == "nobody" else [L.ids[x.group("n")] for x in self.rx.person.finditer(m.group("list"))]
                more = int(m.group("more") or 0)
                self.cov["here/life"] += 1
                self.cov["here/life_more"] += bool(more)
                if listed != present[:HERE_SHOWN] or more != max(0, len(present) - HERE_SHOWN):
                    return self.bad("here", "life", life[:240], ctx,
                                    f"state: {len(present)} here, {[L.names[o] for o in present[:HERE_SHOWN]]}")
                return self.ok("here")
            m = self.rx.here.search(first[0])
            if m is None:
                return
            text = m.group("list")
            self.cov["here/situation"] += 1
            crowd = re.fullmatch(r"(?P<n>\d+) people", text)
            if text == "nobody":
                listed, omitted = [], 0
            elif crowd:
                listed, omitted = [], int(crowd.group("n"))
            else:
                mm = re.match(r"^(?P<list>.*?)(?: and (?P<n>\d+) others)?$", text)
                labels = list(self.rx.person.finditer(mm.group("list")))
                anon = re.findall(r"#(\d+) \(", mm.group("list"))
                listed = [L.ids[x.group("n")] for x in labels] or [int(x) for x in anon]
                omitted = int(mm.group("n") or 0)
            self.cov["here/situation_cut"] += bool(omitted)
            if any(o not in present for o in listed) or len(listed) + omitted != len(present) \
                    or listed != sorted(listed):
                return self.bad("here", "situation", m.group(0).strip()[:240], ctx,
                                f"state: {len(present)} here: {[L.names[o] for o in present][:14]}")
            self.ok("here")

        # ------------------------------------------------------------------------------ the Now's state facts
        def good_of_word(self, w):
            """food, coin, or the good a count's word names ("hoe", "hoes", "wood", "remedies")."""
            from asiimov.goods import GOODS
            if w in ("food", "coin"):
                return w
            for g, r in GOODS.items():
                if w in (g, r["words"]["one"].split(" ", 1)[1], r["words"]["many"].split(" ", 1)[1]):
                    return g
            return None

        def state_facts(self, h, body, ctx):
            """The Now section's facts of the world's state at the prompt's tick (Checker.live, as the sealed tool's
            v4-5 reads hunger): where the holder is, its hunger and what it carries, the food price, the market's
            stock and prices and the village goods' prices, and the sickness of the holder, its family and those it
            heard of (sim.py _situation and _current_concerns; sim_living's head and _life_sick_status)."""
            live, L = self.live, self.log
            if live is None:
                return
            key = (h, ctx["tick"], ctx["kind"], "state", hash(body))
            if key in self.seen:
                return
            self.seen.add(key)
            st, a = live.state, live.state["agents"][h]
            inv = a["inv"]

            def fact(ok, sub, text, why=""):
                return self.ok("state") if ok else self.bad("state", sub, text.strip()[:240], ctx, why)
            m = re.search(r"(?:^| )You are at (?P<p>[a-z_0-9]+|None)\.", body)
            if m and m.group("p") == "None" and a["place"] is None and ctx.get("kind") == "decide" \
                    and self.engine <= KNOWN_UNTIL:
                # sim_talk._decide_prompt: "You are at {t['place']}." with the raw place (KNOWN["decide_at_none"])
                self.bad("known", "decide_at_none", m.group(0).strip(), ctx,
                         "out in the open" if not a.get("route") else f"on the way to {a['route'].get('to')}")
            elif m:
                fact(a["place"] == m.group("p"), "place", m.group(0), f"state: at {a['place']}")
            m = re.search(r"(?:^| )You are on your way to the (?P<p>[a-z_0-9]+)\.", body)
            if m:
                fact(a["place"] is None and (a.get("route") or {}).get("to") == m.group("p"), "place", m.group(0),
                     f"state: at {a['place']}, route {a.get('route')}")
            if "You are out in the open, between places." in body:
                fact(a["place"] is None and not a.get("route"), "place", "You are out in the open, between places.",
                     f"state: at {a['place']}")
            m = re.search(r"(?:^| )Hunger (?P<n>\d+)/1000\.", body)
            if m:
                fact(int(m.group("n")) == a["needs"]["hunger"], "hunger", m.group(0),
                     f"state: {a['needs']['hunger']}")
            for m in re.finditer(r"(?:^| )You carry (?P<x>[^.\n]+)\.", body):
                for part in re.split(r", | and ", m.group("x")):
                    mm = re.fullmatch(r"(?P<n>\d+) (?P<w>[a-z]+)", part)
                    if mm is None:
                        continue  # a thing in hand ("a flower"), read by the sealed things rules
                    g = self.good_of_word(mm.group("w"))
                    if g is None:
                        self.bad("state", "unparsed", m.group(0).strip(), ctx)
                        continue
                    fact(inv.get(g, 0) == int(mm.group("n")), "carry", m.group(0), f"state: {g} {inv.get(g, 0)}")
            m = re.search(r"(?:^| )Food costs (?P<p>\d+) coin", body)
            if m and hasattr(live, "_price"):
                fact(int(m.group("p")) == live._price(), "price", m.group(0), f"state: {live._price()}")
            m = re.search(r" The market has (?P<x>[^.]+)\.", body)
            if m:
                for part in m.group("x").split(", "):
                    mm = re.fullmatch(r"(?P<n>\d+) (?P<w>[a-z]+) at (?P<p>\d+) coin", part)
                    g = self.good_of_word(mm.group("w")) if mm else None
                    if g is None:
                        self.bad("state", "unparsed", m.group(0).strip(), ctx)
                        continue
                    if g == "food":
                        got = (st.get("market_food"), live._price())
                    else:
                        got = ((st.get("goods_stall") or {}).get(g, {}).get("stock"), live._good_price(g))
                    fact(got == (int(mm.group("n")), int(mm.group("p"))), "market", part, f"state: {got}")
            m = re.search(r"(?:^| )Village goods prices: (?P<x>.+?)(?: As a |$|\n| Makers: )", body)
            if m:
                for mm in re.finditer(r"(?:^|, )(?P<g>[a-z]+) (?P<p>\d+) coin \(", m.group("x")):
                    g = mm.group("g")
                    fact(hasattr(live, "_good_price") and live._good_price(g) == int(mm.group("p")), "goods_price",
                         mm.group(0).lstrip(", "), f"state: {live._good_price(g) if hasattr(live, '_good_price') else '?'}")
            m = re.search(rf"(?:^| )(?P<n>{self.NM}) \((?P<role>[a-z]+)(?P<kin>, your family)?\) is here with you\. They "
                          rf"carry (?P<f>food|no food)\.(?P<hu> They look hungry\.)?", body)
            if m and hasattr(live, "_talk_params"):  # the decide call's two facts it sees of the speaker (_decide)
                sp = st["agents"][L.ids[m.group("n")]]
                kin = sp["id"] in st["families"][a["family"]]["members"]
                want = (sp["role"], kin, "food" if sp["inv"]["food"] > 0 else "no food",
                        sp["needs"]["hunger"] >= live._talk_params()["hungry_at"])
                fact((m.group("role"), bool(m.group("kin")), m.group("f"), bool(m.group("hu"))) == want, "seen",
                     m.group(0), f"state: {want}")
            m = re.search(r"(?:^|(?<=\s))Your family: (?P<x>[^.\n]+)\.", body)
            if m:  # the view's kin: every other member of the family, in its order (Sim._view)
                fam = [x for x in st["families"][a["family"]]["members"] if x != h]
                said = []
                for part in ([] if m.group("x") == "none" else m.group("x").split(", ")):
                    mm = re.fullmatch(rf"(?P<n>{self.NM})(?: \(#(?P<id>\d+)\))?", part)
                    if mm is None or mm.group("id") and int(mm.group("id")) != L.ids[mm.group("n")]:
                        said = None
                        break
                    said.append(L.ids[mm.group("n")])
                fact(said == fam, "family", m.group(0), f"state: {[L.names[x] for x in fam]}")
            self.sick_facts(h, body, ctx, fact)

        def sick_facts(self, h, body, ctx, fact):
            """Sickness in the Now: the holder's own, its family's, the news it holds (Sim._current_concerns) and
            the recovery words of a living turn's head (_life_sick_status)."""
            live, L = self.live, self.log
            sk = live.state.get("sick") or {}
            ill, dosed = sk.get("ill", {}), sk.get("dosed", {})
            ag = live.state["agents"]
            m = re.search(r"(?:^| )You are sick \((?P<w>already took a remedy, still recovering|a remedy helps you recover "
                          r"sooner)\)\.", body)
            if m:
                fact(str(h) in ill and (str(h) in dosed) == m.group("w").startswith("already"), "sick_self",
                     m.group(0), f"state: ill {str(h) in ill}, dosed {str(h) in dosed}")
            m = re.search(rf"(?:^| )(?P<x>{self.NM}(?:, {self.NM})*) in your family (?:is|are) sick \((?P<w>a remedy helps "
                          rf"them recover sooner|already took a remedy, still recovering)\)\.", body)
            if m:
                fam = [x for x in live.state["families"][ag[h]["family"]]["members"] if x != h and str(x) in ill]
                said = [L.ids[n] for n in re.findall(self.NM, m.group("x"))]
                needs = any(str(x) not in dosed for x in fam)
                fact(said == fam and needs == m.group("w").startswith("a remedy") and str(h) not in ill, "sick_family",
                     m.group(0), f"state: ill of the family {[L.names[x] for x in fam]}")
            m = re.search(rf"(?:^| )You heard (?P<x>{self.NM}(?:, {self.NM})*) (?:is|are) sick\.", body)
            if m:
                news = (sk.get("news") or {}).get(str(h), {})
                want = [int(k) for k in sorted(news, key=int) if k in ill and int(k) != h][:2]
                said = [L.ids[n] for n in re.findall(self.NM, m.group("x"))]
                fact(said == want, "sick_news", m.group(0), f"state: {[L.names[x] for x in want]}")
            for m in re.finditer(rf"(?:^| )(?:Your recovery|(?P<x>{self.NM}) \(your family\)): (?P<w>[a-z0-9 ,]+)\.", body):
                x = L.ids[m.group("x")] if m.group("x") else h
                words = self.sick_words(x, ctx["idx"] - 1, ctx["tick"])
                fact(m.group("w") in words - {""}, "sick_status", m.group(0), f"log: {sorted(words)}")

        def goals(self, prompt, h, ctx):
            """ "# Today's plan" and "# My intentions" (memory.render_files' goals, never read by the sealed tool):
            the plan's blocks and the intent's steps the holder holds in the world's state."""
            for sec in re.split(r"\n\n(?=# )", prompt):
                head, _, body = sec.partition("\n")
                if head == "# Today's plan":
                    plan, _, it = body.partition("# My intentions\n")  # a clip (memory._clip) kept no blank line
                    self.plan_section(h, plan, ctx)
                    if it:
                        self.intent_section(h, it, ctx)
                elif head == "# My intentions":
                    self.intent_section(h, body, ctx)

        def plan_section(self, h, body, ctx):
            """Each "- ACTIVITY HH:00-HH:00" is a block of the holder's plan, in order; a goals section over its
            budget keeps its tail lines (memory._clip), so the lines said are the plan's last ones."""
            plan = self.live.state["agents"][h]["plan"]
            want = [f"- {b['activity']} {b['start_h']:02d}:00-{b['end_h']:02d}:00" for b in plan]
            got = [x for x in body.split("\n") if x]
            if got == want or got and want[len(want) - len(got):] == got:
                self.cov["state/plan_clipped"] += got != want
                return self.ok("state")
            self.bad("state", "plan", "\n".join(got)[:300], ctx, f"state: {want[:4]}")

        def intent_section(self, h, body, ctx):
            """ "- GOAL: now STEP[; then STEP, ...]": the holder's intent in the world's state, from its step under
            way (memory.render_intent), its targets by name, with or without their ids."""
            it, got, L = self.live.state["agents"][h].get("intent"), body.strip(), self.log
            if not it or it["i"] >= len(it["steps"]):
                return self.bad("state", "intent_none", got[:300], ctx, "no intent under way") if got else None
            wants = []
            for named in (False, True):
                desc = [s["do"].replace("_", " ") + (f" {L.names[s['target']]}" + ("" if named else f" (#{s['target']})")
                                                       if s["target"] is not None else "") for s in it["steps"][it["i"]:]]
                wants.append(f"- {it['goal']}: now {desc[0]}" + (f"; then {', '.join(desc[1:])}" if desc[1:] else ""))
            if got in wants:
                return self.ok("state")
            self.bad("state", "intent", got[:300], ctx, f"state: {wants[0][:200]}")

        def relnote(self, h, line, ctx):
            """ "- X: affinity A[, never met][, note]" (# People I know, and a decide call's one line): A is the
            holder's record of X in the world's state (memory._relationship_lines), and a record of X is held; the
            sealed rule reads the tag and the note, never the number."""
            m = re.match(rf"^- (?P<n>{self.NM})(?: \(#\d+\))?: affinity (?P<a>-?\d+)(?:,|$)", line)
            live = getattr(self, "live", None)
            if m is not None and live is not None and m.group("n") in self.log.ids:
                rel = live.state["agents"][h]["relationships"].get(str(self.log.ids[m.group("n")]))
                if rel is None:
                    self.bad("state", "affinity_none", line[:200], ctx, "the holder keeps no record of them")
                elif rel["affinity"] != int(m.group("a")):
                    self.bad("state", "affinity", line[:200], ctx, f"state: affinity {rel['affinity']}")
                else:
                    self.ok("state")
            return super().relnote(h, line, ctx)

        # ------------------------------------------------------------------------------ a turn's Now
        def life(self, h, kind, body, ctx):
            """A turn's Now: each ledger line's 'between you' (F4) and the Why line's 'since then' (F3a) read
            and peeled, new reasons read (sick kin, a good lacking for work), then the sealed rule."""
            if kind != "turn":
                return super().life(h, kind, body, ctx)
            L, N = self.log, self.NM
            lines = body.split("\n")
            a = next((j for j, ln in enumerate(lines) if ln.startswith("Right now: ")), None)
            b = next((j for j, ln in enumerate(lines) if ln.startswith("Why it is your turn: ")), None)
            if a is None or b is None or b < a:
                return super().life(h, kind, body, ctx)
            why = lines[b]
            who = self.turn_who(why)
            seen_between = False
            for j in range(a + 1, b):
                ln = lines[j]
                mb = self.rx.between.match(ln)
                if mb is None:
                    continue
                rest = ln[mb.end():].lstrip(" ")
                mo = re.search(N, rest)
                o = L.ids[mo.group(0)] if mo else who
                if o != who:
                    self.bad("between", "not_the_turns", ln[:240], ctx, f"the turn is about {L.names.get(who)}")
                seen_between |= o == who
                lines[j] = self.between_peel(h, o, ln, ctx, presence=False)
                if not lines[j]:
                    lines[j] = None
            if who is not None and not seen_between:
                want = self.between_want(h, who, ctx["tick"], ctx["idx"])
                if want:
                    self.bad("between", "missing", why[:200], ctx, f"log: {want}")
                else:
                    self.ok("between")
            elif who is not None:
                self.cov["between/turn"] += 1
            lines[b] = self.why_peel(h, why, who, ctx)
            return super().life(h, kind, "\n".join(x for x in lines if x is not None), ctx)

        def want_turn(self, h, why, here, awake, ms, ctx):
            hook = self.__dict__.pop("_hook", None)  # an Engine 152 reason, said to the sealed rule as a stand-in
            if hook is None:
                return super().want_turn(h, why, here, awake, ms, ctx)
            why0, ms_, ml_, *mr = hook
            return self.want_hook(h, why0, ms_, ml_, here, awake, ctx, *mr)

        def turn_who(self, why):
            """Whom a turn is about, by its Why line, for the forms that name them first (else None)."""
            N = self.NM
            for pat in (rf"^Why it is your turn: (?P<s>{N}) said to you: ",
                        rf"^Why it is your turn: you set out to find (?P<s>{N}), ",
                        rf"^Why it is your turn: (?P<s>{N}) is here with you, a moment you were waiting for",
                        rf"^Why it is your turn: (?P<s>{N}) promised (?:you |to come and find you)",
                        rf"^Why it is your turn: you owe (?P<s>{N}) ",
                        rf"^Why it is your turn: about (?P<s>{N}), you meant to: ",
                        rf"^Why it is your turn: (?P<s>{N}), whom you ",
                        rf"^Why it is your turn: (?P<s>{N}) of your family is ",
                        rf"^Why it is your turn: you promised (?:to come and find )?(?P<s>{N})",
                        rf"^Why it is your turn: you last spoke with (?P<s>{N}) at least a day ago\.$"):
                m = re.match(pat, why)
                if m:
                    return self.log.ids[m.group("s")]
            for pat in B.FEEL_CAUSE.values():
                m = re.match(r"^Why it is your turn: " + pat.format(w=rf"(?P<s>{N})"), why)
                if m:
                    return self.log.ids[m.group("s")]
            return None

        def why_peel(self, h, why, who, ctx):
            """The Why line's 'since then' (an aim's trigger; an arrival's or a moment's 'you meant to'), read and
            taken out; a reason Engine 152 added (sick kin with no remedy, a good lacking for work) read here,
            and None returned for it (the sealed rule has no such reason)."""
            L, i = self.log, ctx["idx"]
            ma = re.match(rf"^Why it is your turn: about (?P<s>{self.NM}), you meant to: (?P<d>.*) \(set (?:today at "
                          rf"\d\d:\d\d|yesterday|on Day \d+)\)(?P<rest>.*)$", why)
            mm = re.search(r"\(you meant to: (?P<d>.*?)(?P<since>; since then: .*)?\)\.$", why) if ma is None else None
            if ma:  # an aim's trigger (Living's "aim" want): its since then is the trigger's, said whether or not empty
                rest = ma.group("rest")
                end = re.search(r"(?:, and [A-Z][^,;]*? is here with you|\. [A-Z][^.;]*? is not here; you could go and "
                                r"find them)?\.$", rest)
                said = rest[:end.start()] if end else rest
                if end is None or said and not said.startswith("; since then: "):
                    self.bad("since", "unparsed", why[:240], ctx)
                else:
                    trig = [e for e in L.evs(ctx["tick"], i, ("trigger",)) if e.actor == h]
                    self.since_check(h, L.ids[ma.group("s")], said, why, ctx, "why", do=ma.group("d"),
                                     also_before=trig[-1].id if trig else None)
                    why = why[:ma.start("rest")] + rest[end.start():]
            elif mm:  # an arrival's or a moment's "(you meant to: ...)", where it is an aim held about them
                self.since_check(h, who, mm.group("since") or "", why, ctx, "meant", do=mm.group("d"))
                if mm.group("since"):
                    why = why[:mm.start("since")] + why[mm.end("since"):]
            elif "; since then: " in why:
                self.bad("since", "unparsed", why[:240], ctx)
            ms = re.match(rf"^Why it is your turn: (?P<s>{self.NM}) of your family is sick and your household has no "
                          rf"remedy(?P<w>, and (?P=s) is here with you|\. (?P=s) is not here; you could go and find "
                          rf"them)\.$", why)
            ml = re.match(r"^Why it is your turn: you lack (?P<g>[a-z]+) for work and are working at half pace; people "
                          r"here may help or trade\.$", why)
            mr = re.match(rf"^Why it is your turn: you last spoke with (?P<s>{self.NM}) at least a day ago\.$", why)
            if ms:  # read by want_hook: its where as the sealed rule reads a wanting turn's, its trigger, its state
                self._hook = (why, ms, None)
                return f"Why it is your turn: {ms.group('s')} of your family is hungry and has no food{ms.group('w')}."
            if ml or mr:  # (proactive living's reconnect, an E156-era reason first said in a world Engine 157 runs)
                self._hook = (why, None, ml, mr)
                return "Why it is your turn: you feel lonely."
            return why

        def want_where(self, h, who, name, w, here, awake):
            """A wanting turn's where (", and S is here with you" or ". S is not here; you could go and find them"),
            which Sim._where says from the tick's perception, read by the sealed rule's own test (Checker.want_turn):
            here only where S is in the Here-with-you list (or the list is cut, or S is a player's body in reach),
            not here only where S is not awake in it. None where it holds, else why not."""
            L, live = self.log, self.live
            listed = re.search(rf"{re.escape(name)} \(", here) is not None
            said_here = w.startswith(", and")
            if who in L.held and live is not None:
                a_, o_ = live.state["agents"][h], live.state["agents"][who]
                if said_here != (listed or o_["place"] is not None and o_["place"] == a_["place"] or live._near(a_, o_)):
                    return f"the body is {'not ' if said_here else ''}in reach"
            elif who in awake and not said_here or said_here and not (listed or who in L.held or here.count("(") >= 12):
                return here[:160]
            return None

        def want_hook(self, h, why, ms, ml, here, awake, ctx, mr=None):
            """Engine 152's Day-1 hooks as a wanting turn's reason: the trigger the log filed for it, where the one
            it is about is (sick kin), and the state it stands on (a sick member of the family not dosed, no remedy
            in the household; or a good the holder's trade needs, none held). Returns whom the turn is about."""
            L, live, t, i = self.log, self.live, ctx["tick"], ctx["idx"]
            trs = [e for e in L.evs(t, i, ("trigger",)) if e.actor == h and e.data.get("when") == "want"]
            e = trs[-1] if trs else None
            if mr is not None:
                return self.reconnect_want(h, why, mr, e, ctx)
            kind = "sick_kin" if ms else "lack_good"
            who = L.ids[ms.group("s")] if ms else None
            self.cov[f"life/want_{kind}"] += 1
            if e is None:
                self.bad("life", "want_no_trigger", why[:240], ctx)
                return who
            if ms:
                if e.data.get("who") != who or not str(e.data.get("key", "")).endswith(f":{who}"):
                    self.bad("life", "want_differs", why[:240], ctx, f"log: {e.data}")
                    return who
                where = self.want_where(h, who, ms.group("s"), ms.group("w"), here, awake)
                if where is not None:
                    self.bad("life", "want_where", why[:240], ctx, where)
                    return who
                if live is not None:
                    st, ag = live.state, live.state["agents"]
                    sk = st.get("sick", {})
                    fam = st["families"][ag[h]["family"]]["members"]
                    rem = [g for g, r in (live._goods() or {}).get("items", {}).items() if r.get("use") == "sick"]
                    if who not in fam or str(who) not in sk.get("ill", {}) or str(who) in sk.get("dosed", {}):
                        self.bad("life", "want_state", why[:240], ctx, f"{L.names[who]} is not sick, undosed kin")
                        return who
                    if any(ag[x]["inv"].get(g, 0) > 0 for x in fam for g in rem):
                        self.bad("life", "want_state", why[:240], ctx, "the household holds a remedy")
                        return who
            else:
                g = self.good_of_bare(ml.group("g"))
                if e.data.get("who") is not None or not str(e.data.get("key", "")).endswith(":" + g):
                    self.bad("life", "want_differs", why[:240], ctx, f"log: {e.data}")
                    return who
                if live is not None and live.state["agents"][h]["inv"].get(g, 0) > 0:
                    self.bad("life", "want_state", why[:240], ctx, f"it holds {ml.group('g')}")
                    return who
            self.ok("life")
            return who

        FEEL_TALK = ("talk", "said", "reply", "spoke")  # sim_living.FEEL_TALK: a direct line between two

        def last_line(self, a, b, before):
            """The latest direct line between a and b before event `before`, either way, as Living's familiarity
            scan keeps it for a reconnect (a talk, a line said or spoken, a reply in words that is not an aside),
            or None."""
            for e in reversed(self.log.ev[:before]):
                o = e.data.get("to", e.data.get("with")) if e.kind in self.FEEL_TALK else None
                if type(o) is int and {e.actor, o} == {a, b} and a != b \
                        and (e.kind != "reply" or e.data.get("says") and not e.data.get("apart")):
                    return e
            return None

        def reconnect_want(self, h, why, m, e, ctx):
            """Proactive living's reconnect (Living._reconnect), "you last spoke with N at least a day ago.": the
            trigger the log filed for the turn is a reconnect about N, citing the pair's latest direct line before
            the prompt (last_line), and that line is a day old or more. Returns whom the turn is about."""
            L, t = self.log, ctx["tick"]
            who = L.ids[m.group("s")]
            self.cov["life/want_reconnect"] += 1
            if e is None:
                self.bad("life", "want_no_trigger", why[:240], ctx)
                return who
            if (e.data.get("kind"), e.data.get("who"), e.data.get("key")) != ("reconnect", who, f"reconnect:{who}"):
                self.bad("life", "want_differs", why[:240], ctx, f"log: {e.data}")
                return who
            last = self.last_line(h, who, ctx["idx"])
            if last is None or e.data.get("cites") != last.id:
                self.bad("life", "want_state", why[:240], ctx,
                         f"their latest line is {last.id if last else None}, the trigger cites {e.data.get('cites')}")
            elif t - last.tick < TPD:
                self.bad("life", "want_state", why[:240], ctx, f"they last spoke at tick {last.tick}, now {t}")
            else:
                self.ok("life")
            return who

        def good_of_bare(self, word):
            from asiimov.goods import GOODS
            return next((g for g, r in GOODS.items() if r["words"]["bare"] == word), word)

        # ------------------------------------------------------------------------------ the choose call
        def choose(self, prompt, h, tick, idx):
            """The goods `choose` call's Now (never read by the sealed tool, which wrapped no sim_choose prompt):
            its clock, what the holder holds, the good's price, its makers, the stall, the family's holdings.
            Returns the prompt with its clock said as every other prompt says it, for the sealed rules."""
            L, live = self.log, self.live
            ctx = {"agent": h, "kind": "choose", "tick": tick, "idx": idx}
            head, sep, rest = prompt.partition("# Now (choose)\n")
            if not sep:
                return prompt
            body = rest.split("\n\n# ", 1)[0]
            lines = body.split("\n")
            m = re.match(r"^Day (\d+), (\d\d):(\d\d)\.$", lines[0])
            right = f"Day {tick // TPD + 1}, {clock(tick)}."
            if m is None:
                self.bad("choose", "unparsed", lines[0], ctx)
            elif lines[0] == right:
                self.ok("now")
            elif (int(m.group(1)), int(m.group(2)), m.group(3)) == (tick // TPD, (tick % TPD) * 10 // 60, "00") \
                    and self.engine <= KNOWN_UNTIL:
                # sim_choose._choose_situation: "Day {tick // TICKS_PER_DAY}, {hour}:00." - the day counted from 0
                # and the minutes dropped, where every other prompt says "Day 1, 03:10." (KNOWN["choose_clock"])
                self.bad("known", "choose_clock", lines[0], ctx, f"built at {right}")
            else:
                self.bad("now", "clock", lines[0], ctx, f"built at {right}")
            if live is not None:
                self.choose_facts(h, lines[1:], ctx)
            return head + sep + right + rest[len(lines[0]):]

        def choose_facts(self, h, lines, ctx):
            live, L = self.live, self.log
            st, ag = live.state, live.state["agents"]
            a = ag[h]
            for ln in lines:
                m = re.match(r"^You hold (\d+) coin and (\d+) food\.$", ln)
                if m:
                    ok = (int(m.group(1)), int(m.group(2))) == (a["inv"]["coin"], a["inv"]["food"])
                    self.ok("choose") if ok else self.bad("choose", "holds", ln, ctx,
                                                          f"state: {a['inv']['coin']} coin, {a['inv']['food']} food")
                    continue
                m = re.match(r"^One unit of (?P<g>[a-z]+) costs (?P<p>\d+) coin in the village today\.$", ln)
                if m:
                    g = self.good_of_bare(m.group("g"))
                    p = live._good_price(g) if hasattr(live, "_good_price") else None
                    self.ok("choose") if p is None or int(m.group("p")) == p else \
                        self.bad("choose", "price", ln, ctx, f"state: {p}")
                    continue
                m = re.match(rf"^- (?P<n>{self.NM}) \((?P<role>[a-z]+)\), ", ln)
                if m:
                    o = L.ids[m.group("n")]
                    if L.role.get(o) != m.group("role") or L.family_of.get(o) == L.family_of.get(h) or o == h:
                        self.bad("choose", "maker", ln, ctx, f"a {L.role.get(o)}, family {L.family_of.get(o)}")
                    else:
                        self.ok("choose")
                    continue
                m = re.match(r"^In your family: (?P<x>.+)\.$", ln)
                if m:
                    for part in m.group("x").split("; "):
                        mm = re.match(rf"^(?P<n>{self.NM}) holds (?P<k>\d+) (?P<w>.+)$", part)
                        g = self.good_of_bare(re.sub(r"s$", "", mm.group("w"))) if mm else None
                        if mm is None or ag[L.ids[mm.group("n")]]["inv"].get(g, ag[L.ids[mm.group("n")]]["inv"].get(
                                self.good_of_bare(mm.group("w")), -1)) != int(mm.group("k")):
                            self.bad("choose", "family_holds", part, ctx)
                        else:
                            self.ok("choose")
                    continue
                m = re.match(r"^Food in your family: (?P<x>.+)\.$", ln)
                if m:
                    for part in m.group("x").split("; "):
                        mm = re.match(rf"^(?P<n>{self.NM}) has (?P<k>\d+)$", part)
                        if mm is None or ag[L.ids[mm.group("n")]]["inv"]["food"] != int(mm.group("k")):
                            self.bad("choose", "family_food", part, ctx)
                        else:
                            self.ok("choose")
                    continue
                m = re.match(rf"^(?P<x>{self.NM}(?:, {self.NM})*) (?P<v>is|are) sick at home and the house has no "
                             rf"(?P<g>[a-z]+)\.(?= |$)", ln)
                if m:
                    self.sick_home(h, m, ctx)

        def sick_home(self, h, m, ctx):
            """The choose call's "N[, N] is/are sick at home and the house has no G." (sim_choose._choose_situation,
            a remedy's lack): every one of the family sick now, in the family's order, and none of it, but a body a
            player holds, holding G, a good whose use is the sickness (Economy._sick_needs)."""
            live, L = self.live, self.log
            st, ag = live.state, live.state["agents"]
            fam = st["families"][ag[h]["family"]]["members"]
            ill = (st.get("sick") or {}).get("ill", {})
            want = [ag[x]["name"] for x in fam if str(x) in ill]
            said = re.findall(self.NM, m.group("x"))
            g = self.good_of_bare(m.group("g"))
            row = ((live._goods() or {}).get("items") or {}).get(g) if hasattr(live, "_goods") else None
            held = [ag[x]["name"] for x in fam if row is not None and not live._possessed(ag[x])
                    and ag[x]["inv"].get(g, 0) > 0]
            self.cov["choose/sick_home"] += 1
            if said != want or m.group("v") != ("is" if len(said) == 1 else "are"):
                self.bad("choose", "sick_who", m.group(0), ctx, f"state: sick of the family {want}")
            elif row is None or row.get("use") != "sick":
                self.bad("choose", "sick_good", m.group(0), ctx, f"{m.group('g')}: {row and row.get('use')}")
            elif held:
                self.bad("choose", "sick_house", m.group(0), ctx, f"state: {held} hold {m.group('g')}")
            else:
                self.ok("choose")

        # ------------------------------------------------------------------------------ notes, E128 to E156
        def modern_notes(self):
            """Note shapes engines 128 to 158 added, each read against its cause in the log."""
            N = self.NM
            A, B_ = f"(?P<a>{N})", f"(?P<b>{N})"
            PL = rf"(?P<pl>at home|at {N}'s home|out in the open)"  # sim_talk._note_place's home and open words
            ST = r"\((?P<st>[a-z0-9 ,]+)\)"  # sim_sickness._sick_status
            return [
                # E151 (sim_claims._note_pass_teller): the teller's own note of a pass, with the listener's role
                (rf"told (?P<x>{N}) \((?P<role>[a-z]+)\): (?P<c>.+)", self.n_told_pass),
                # sim_talk._meet and Talk's talk notes at a home or in the open (the sealed rules read "at the X")
                (rf"went to see {B_} {PL}", self.n_meet_out_at),
                (rf"{A} came to see me {PL}", self.n_meet_in_at),
                (rf"talked with {B_} {PL}", self.n_talk_at),
                # sim_economy._note_tool_spent: a wearing good used up at work
                (r"my (?P<w>[a-z]+) wore out while working", self.n_worn),
                # sim_sickness: a dose, as its giver, its household, those near and the sick one have it, with the
                # sickness's status then; the news of it with its status; a remedy handed over, as those near saw it
                (rf"gave {B_} my remedy for the sickness {ST}", self.n_dose_gave_st),
                (rf"{A} took (?:a remedy|(?P<m>{N})'s remedy) {ST}", self.n_dose_kin),
                (rf"saw {A} take (?:a remedy|(?P<m>{N})'s remedy) {ST}", self.n_dose_seen),
                (rf"recovering from sickness {ST}", self.n_dose_self),
                (rf"heard from {A} that {B_} is sick {ST}", self.n_heard_sick_st),
                (rf"saw {B_} get a remedy from {A} \((?P<r>{N}) (?P<d>[a-z0-9 ,]+)\)", self.n_remedy_seen_trade),
                (rf"saw {A} give {B_} a remedy \((?P<r>{N}) (?P<d>[a-z0-9 ,]+)\)", self.n_remedy_seen_gift),
                # Engine 157 (F3b, Living._trade_scan): an intention about a trade, ended once its good moved that way
                (rf"I sold {B_} (?P<w>\d+ [a-z]+); I no longer mean to: (?P<do>.+)", self.n_trade_sold),
                (rf"I gave {B_} (?P<w>\d+ [a-z]+); I no longer mean to: (?P<do>.+)", self.n_trade_gave),
                (rf"I bought (?P<w>\d+ [a-z]+) from {B_}; I no longer mean to: (?P<do>.+)", self.n_trade_bought),
                (rf"{A} gave me (?P<w>\d+ [a-z]+); I no longer mean to: (?P<do>.+)", self.n_trade_given),
                # Engine 157 (E2B): a held body's gift to the village and its sale of food (sim_player, sim_economy),
                # the granary's meals (K1), work for someone else and its news (sim_work, P1-1)
                (r"gave (?P<n>\d+) (?P<g>coin|food) to the village (?P<into>chest|store)", self.n_chest_gave),
                (r"sold (?P<n>\d+) food at the market for (?P<c>\d+) coin", self.n_sold_food),
                (r"ate from the village granary", self.n_granary_kin),
                (r"got 1 food from the village granary", self.n_granary_alms),
                (rf"worked (?P<w>the [a-z ]+) for {B_}: (?P<n>\d+) food", self.n_worked_out),
                (rf"{A} worked (?P<w>the [a-z ]+) for me", self.n_worked_in),
                # Engine 158 (F-C): the winter hearth (Economy._hearth, _do_light_hearth) and the village shelf's
                # remedy (Sickness._shelf_dose)
                (r"lit the hearth", self.n_hearth_lit),
                (r"lit the hearth with wood from the village shelf", self.n_hearth_shelf),
                (r"the hearth was cold tonight", self.n_hearth_cold),
                (r"took a remedy from the village shelf", self.n_shelf_remedy),
            ]

        # Engine 158 (F-C) notes
        def n_hearth_lit(self, h, t, i, m):
            """ "lit the hearth": the holder's family's hearth lit at t with its own wood (the night's rule, its payer
            the member with the most, or a held body's light_hearth): a `spent` on "hearth" for it, not the shelf's."""
            f = self.log.family_of.get(h)
            return None if self._find(t, i, ("spent",), lambda e: e.data.get("on") == "hearth"
                                      and e.data.get("household") == f and "store" not in e.data) else \
                "no hearth lit for the household"

        def n_hearth_shelf(self, h, t, i, m):
            """ "lit the hearth with wood from the village shelf": the shelf's wood burned for the holder's family at
            t (its `store_out` for the hearth, and the `spent` citing it)."""
            f = self.log.family_of.get(h)
            outs = {e.id for e in self.log.evs(t, i, ("store_out",)) if e.data.get("why") == "hearth"
                    and e.data.get("household") == f}
            return None if self._find(t, i, ("spent",), lambda e: e.data.get("on") == "hearth"
                                      and e.data.get("household") == f and set(e.parents) & outs) else \
                "no shelf wood burned for the household"

        def n_hearth_cold(self, h, t, i, m):
            """ "the hearth was cold tonight": the holder's family's hearth gone cold at t (a `cold` naming it and the
            holder among its members)."""
            f = self.log.family_of.get(h)
            return None if self._find(t, i, ("cold",), lambda e: e.data.get("household") == f
                                      and h in (e.data.get("members") or ())) else "no cold hearth for the household"

        def n_shelf_remedy(self, h, t, i, m):
            """ "took a remedy from the village shelf" (Sickness._shelf_dose): a remedy the shelf handed the sick
            holder at t, and taken (its dose cites the `store_out`)."""
            outs = {e.id for e in self.log.evs(t, i, ("store_out",)) if e.data.get("why") == "sick"
                    and e.data.get("to") == h and e.data.get("remedy") == 1}
            return None if self._find(t, i, ("spent",), lambda e: e.actor == h and e.data.get("on") == "sick"
                                      and set(e.parents) & outs) else "no remedy from the shelf"

        # Engine 157 (E2B) notes
        def n_chest_gave(self, h, t, i, m):
            """ "gave N coin to the village chest" / "gave N food to the village store" (Player._do_give_chest): the
            holder's own gift at t, as its chest_gift has it, coin into the chest and food into the store."""
            n, g = int(m.group("n")), m.group("g")
            if m.group("into") != ("chest" if g == "coin" else "store"):
                return f"{g} goes into the village {'chest' if g == 'coin' else 'store'}"
            return None if self._find(t, i, ("chest_gift",), lambda e: e.actor == h and e.data.get(g) == n) else \
                "no such gift to the village"

        def n_sold_food(self, h, t, i, m):
            """ "sold N food at the market for C coin" (Economy._do_sell_food): the holder's sale at t, as its
            receipt has it."""
            n, c = int(m.group("n")), int(m.group("c"))
            return None if self._find(t, i, ("receipt",), lambda e: e.actor == h and e.data.get("action") == "sell_food"
                                      and e.data.get("ok") and e.data.get("food") == n and e.data.get("coin") == c) \
                else "no such sale of food"

        def n_granary_kin(self, h, t, i, m):
            """ "ate from the village granary" (Economy._kin_draw): a meal the granary gave the holder at t, eaten."""
            outs = {e.id for e in self.log.evs(t, i, ("store_out",)) if e.actor == h and e.data.get("why") == "kin"}
            return None if self._find(t, i, ("eat",), lambda e: e.actor == h and set(e.parents) & outs) else \
                "no meal from the granary"

        def n_granary_alms(self, h, t, i, m):
            """ "got 1 food from the village granary" (Economy._food_alms): a meal handed to the holder at t."""
            return None if self._find(t, i, ("store_out",), lambda e: e.actor == h and e.data.get("why") == "alms"
                                      and e.data.get("food") == 1) else "no food from the granary"

        def n_worked_out(self, h, t, i, m):
            """ "worked WHERE for B: N food" (Work._worked_for): a unit the holder worked at t for B, at a source
            those words name."""
            b, seen = self._id(m, "b"), self.log.work_seen
            return None if self._find(t, i, ("produce",), lambda e: e.actor == h and e.data.get("for") == b
                                      and e.data.get("food") == int(m.group("n"))
                                      and seen.get(e.id, (None, None))[1] == m.group("w")) else "no work for them"

        def n_worked_in(self, h, t, i, m):
            """ "A worked WHERE for me" (Work._worked_for_told): a unit A worked for the holder at a source those
            words name, made known at t: made then with the holder there and awake (Hooks' record), or its food
            handed over then (a give of A's to the holder citing it)."""
            L, a = self.log, self._id(m, "a")

            def fits(p):
                return p.kind == "produce" and p.actor == a and p.data.get("for") == h \
                    and L.work_seen.get(p.id, (None, None))[1] == m.group("w")
            if any(fits(e) and L.work_seen[e.id][0] for e in L.evs(t, i, ("produce",))):
                return None
            for e in L.evs(t, i, ("receipt",)):
                if e.actor == a and e.data.get("action") == "give_food" and e.data.get("ok") and e.data.get("to") == h \
                        and any(fits(L.ev[p]) for p in e.parents if type(p) is int and 0 <= p < len(L.ev)):
                    return None
            return "no work for the holder made known then"

        def good_of_count(self, words):
            """(good, n) for words the engine says of a count of a good ("1 hoe", "3 wood": goods.count_words), or
            None."""
            from asiimov.goods import GOODS, count_words
            m = re.match(r"^(\d+) ", words)
            n = int(m.group(1)) if m else 0
            return next(((g, n) for g in GOODS if n >= 1 and count_words(g, n) == words), None)

        def n_trade_settled(self, h, t, i, m, how, back):
            """F3b's note (Living._trade_scan): the holder's intention about a trade of that good with N ended
            "settled" at the note's time (the sealed _aim_settled: N, the side, the intention's words), citing a
            transfer between the two after it was set, no theft, that moved the note's count of the good that way;
            "sold" and "bought" where something came back the other way in it, "gave" and "N gave me" where
            nothing did."""
            L = self.log
            who = self._id(m, "b" if "b" in m.groupdict() else "a")
            gn = self.good_of_count(m.group("w"))
            if gn is None:
                return "the goods are not in the engine's words"
            self.cov["note/trade_settled"] += 1
            side = f"{how}:{gn[0]}"
            why = self._aim_settled(h, who, side, t, i, m)
            if why is not None:
                return why
            end = next(e for e in L.evs(t, i, ("life",)) if e.actor == h and (e.data.get("aim_end") or {}).get("why")
                       == "settled" and e.data["aim_end"].get("who") == who and e.data["aim_end"].get("on") == side)
            moved = {x[0]: x for x in self.ledger.between(h, who, i, after=end.data["aim_end"]["set"])}
            x = moved.get(end.parents[0]) if len(end.parents) == 1 else None
            if x is None:
                return "its end cites no transfer between the two after the intention was set"
            mine, theirs, kind = x[2], x[3], x[4]
            n = (mine if how == "sell" else theirs).get(gn[0], 0)
            if kind == "stole" or n != gn[1]:
                return f"the transfer it cites moved {n} {gn[0]} that way ({kind})"
            if bool(theirs if how == "sell" else mine) != back:
                return "the note's verb has the transfer's other side wrong"
            return None

        def n_trade_sold(self, h, t, i, m):
            return self.n_trade_settled(h, t, i, m, "sell", True)

        def n_trade_gave(self, h, t, i, m):
            return self.n_trade_settled(h, t, i, m, "sell", False)

        def n_trade_bought(self, h, t, i, m):
            return self.n_trade_settled(h, t, i, m, "buy", True)

        def n_trade_given(self, h, t, i, m):
            return self.n_trade_settled(h, t, i, m, "buy", False)

        # the place words of a note (sim_talk._note_place), from the world's homes
        def place_said(self, place, viewer, other=None):
            from asiimov.interpret import PLACE_WORDS
            if not place:
                return "out in the open"
            if place in PLACE_WORDS:
                return f"at {PLACE_WORDS[place]}"
            homes = self.homes()
            if place == homes.get(viewer):
                return "at home"
            if other is not None and place == homes.get(other):
                return f"at {self.log.names[other]}'s home"
            owner = next((x for x in sorted(homes) if homes[x] == place), None)
            return f"at {self.log.names[owner]}'s home" if owner is not None else f"at the {place}"

        def homes(self):
            if self.live is not None:
                return {a["id"]: a["home"] for a in self.live.state["agents"]}
            pop = self.log.ev[0].data["population"]
            return {m: f["home"] for f in pop["families"] for m in f["members"] if "home" in f}

        def n_meet_out_at(self, h, t, i, m):
            b = self._id(m, "b")
            return None if self._find(t, i, ("meet",), lambda e: e.actor == h and e.data.get("with") == b
                                      and self.place_said(e.data.get("place"), h, b) == m.group("pl")) else "no meet"

        def n_meet_in_at(self, h, t, i, m):
            a = self._id(m, "a")
            return None if self._find(t, i, ("meet",), lambda e: e.actor == a and e.data.get("with") == h
                                      and self.place_said(e.data.get("place"), h, a) == m.group("pl")) else "no meet"

        def n_talk_at(self, h, t, i, m):
            b = self._id(m, "b")
            return None if self._find(t, i, ("talk",), lambda e: {e.actor, e.data.get("with")} == {h, b}
                                      and self.place_said(e.data.get("place"), h, b) == m.group("pl")) else "no talk"

        def n_worn(self, h, t, i, m):
            from asiimov.goods import GOODS

            def ok(e):
                g = list((e.data.get("goods") or {}).items())
                return e.actor == h and e.data.get("on") == "worn" and len(g) == 1 and g[0][1] == 1 \
                    and g[0][0] in GOODS and GOODS[g[0][0]]["words"]["one"][2:] == m.group("w")
            return None if self._find(t, i, ("spent",), ok) else "no tool worn out"

        # the sickness as the log has it (sim_sickness): ill from a `sick` for the stake's days, a dose's `spent`
        # making it well cure_days sooner, over at its `recover`
        def sick_sync(self, upto):
            L, sk = self.log, self.__dict__.setdefault("sk", SimpleNamespace(n=0, by=collections.defaultdict(list)))
            while sk.n < min(upto, len(L.ev)):
                e = L.ev[sk.n]
                if e.kind in ("sick", "recover") or e.kind == "spent" and e.data.get("on") == "sick":
                    sk.by[e.actor].append(e)
                sk.n += 1
            return sk

        def sick_words(self, x, upto, now=None):
            """The words sim_sickness._sick_status says of x just after event `upto` (at tick `now`, else that
            event's), as a set of those that fit: whether x holds a remedy is not in the log, so an undosed sickness
            fits both of its words."""
            L = self.log
            st = L.ev[0].data["population"]["stakes"]
            days, cure = (st.get("sick") or {}).get("days", 0), (st.get("goods") or {}).get("cure_days", 0)
            ill = dosed = None
            for e in self.sick_sync(upto + 1).by.get(x, ()):
                if e.id > upto:
                    break
                if e.kind == "sick":
                    ill, dosed = e.tick + days * TPD, False
                elif e.kind == "recover":
                    ill, dosed = None, False
                elif ill is not None:
                    ill, dosed = max(e.tick, ill - cure * TPD), True
            if ill is None:
                return {""}
            if not dosed:
                return {"already holds a remedy", "still needs a remedy"}
            rem = ill - (L.ev[upto].tick if now is None else now)
            left = max(1, -(-rem // TPD)) if rem > 0 else 0
            return {"already took a remedy, almost well" if left <= 0 else
                    f"already took a remedy, {left} {'day' if left == 1 else 'days'} left"}

        def doses(self, t, i, sick):
            return [e for e in self.log.evs(t, i, ("spent",)) if e.actor == sick and e.data.get("on") == "sick"]

        def n_dose_gave_st(self, h, t, i, m):
            b = self._id(m, "b")
            es = [e for e in self.doses(t, i, b) if e.data.get("from") == h]
            if not es:
                return "no remedy taken"
            return None if any(m.group("st") in self.sick_words(b, e.id) for e in es) else \
                f"status: the log has {sorted(self.sick_words(b, es[-1].id))}"

        def _dose_said(self, h, t, i, m, kin):
            L, a = self.log, self._id(m, "a")
            giver = self._id(m, "m") if m.group("m") else None
            es = [e for e in self.doses(t, i, a) if e.data.get("from") == giver and h not in (a, giver)]
            if not es:
                return "no remedy taken"
            if (L.family_of.get(h) == L.family_of.get(a)) != kin:
                return "family: " + ("not of the household" if kin else "of the household")
            return None if any(m.group("st") in self.sick_words(a, e.id) for e in es) else \
                f"status: the log has {sorted(self.sick_words(a, es[-1].id))}"

        def n_dose_kin(self, h, t, i, m):
            return self._dose_said(h, t, i, m, True)

        def n_dose_seen(self, h, t, i, m):
            return self._dose_said(h, t, i, m, False)

        def n_dose_self(self, h, t, i, m):
            es = self.doses(t, i, h)
            if not es:
                return "no remedy taken"
            return None if any(m.group("st") in self.sick_words(h, e.id) for e in es) else \
                f"status: the log has {sorted(self.sick_words(h, es[-1].id))}"

        def n_heard_sick_st(self, h, t, i, m):
            L, a, b = self.log, self._id(m, "a"), self._id(m, "b")
            es = [e for e in L.evs(t, i, ("sick_news",)) if e.actor == h and e.data.get("about") == b
                  and e.data.get("by") == a]
            if not es:
                return "no news"
            if L.family_of.get(a) != L.family_of.get(b):  # the status is said only where the teller is family
                return "status: the teller is not of their family"
            return None if any(m.group("st") in self.sick_words(b, e.id) - {""} for e in es) else \
                f"status: the log has {sorted(self.sick_words(b, es[-1].id))}"

        def remedy_moves(self, t, i):
            """The remedies handed over at tick t, as sim_sickness._note_remedy_handover and _note_remedy_deal read
            them: (event, giver, receiver, by trade)."""
            L = self.log
            sick = {g for g, row in L.goods.items() if row.get("use") == "sick"}
            has = (lambda side: any((side or {}).get(g, 0) > 0 for g in sick))
            out = []
            for e in L.evs(t, i, ("receipt", "kept", "mended", "deal")):
                d = e.data
                if e.kind == "receipt" and d.get("ok"):
                    if d.get("action") == "offer" and d.get("why") == "gave":
                        for p in e.parents:
                            x = L.ev[p] if 0 <= p < len(L.ev) else None
                            if x is not None and x.kind == "deal" and x.data.get("ok") and has(x.data.get("gives")):
                                out.append((e, x.data["from"], x.data["to"], False))
                    elif d.get("action") in ("trade", "buy_good") and has(d.get("goods")):
                        out.append((e, d.get("to"), e.actor, True))
                elif e.kind in ("kept", "mended") and not d.get("alone") and has(d.get("gives")):
                    out.append((e, e.actor, d.get("to"), False))
                elif e.kind == "deal" and d.get("ok") and d.get("from") is not None and d.get("to") is not None:
                    if d.get("move") == "offer" and not d.get("gets") and len(e.parents) == 1:
                        continue
                    if has(d.get("gives")):
                        out.append((e, d["from"], d["to"], bool(d.get("gets"))))
                    if has(d.get("gets")):
                        out.append((e, d["to"], d["from"], bool(d.get("gives"))))
            return out

        def _remedy_seen(self, h, t, i, m, trade):
            """ "saw R get a remedy from G (R ...)" (a trade) or "saw G give R a remedy (R ...)": a remedy handed
            from G to R then, R sick; the household of R told R's dose, anyone else that R now holds one."""
            L, g, r = self.log, self._id(m, "a"), self._id(m, "b")
            es = [e for e, x, y, tr in self.remedy_moves(t, i) if (x, y, tr) == (g, r, trade) and h not in (g, r)]
            if not es:
                return "no remedy handed over"
            if self._id(m, "r") != r:
                return "detail: about someone else"
            for e in es:
                words = self.sick_words(r, e.id)
                if words == {""}:
                    continue
                dosed = next(iter(words)).startswith("already took")
                want = words if dosed and L.family_of.get(h) == L.family_of.get(r) else {"now holds a remedy"}
                if m.group("d") in want:
                    return None
            return f"detail: the log has {sorted(self.sick_words(r, es[-1].id))}"

        def n_remedy_seen_trade(self, h, t, i, m):
            return self._remedy_seen(h, t, i, m, True)

        def n_remedy_seen_gift(self, h, t, i, m):
            return self._remedy_seen(h, t, i, m, False)

        def n_told_pass(self, h, t, i, m):
            """ "told X (role): <claim>": a talk or told at t passed X a claim from h, whose origin the words fit
            as h holds it; X's role as the world's."""
            L = self.log
            x = L.ids[m.group("x")]
            if L.role.get(x) != m.group("role"):
                return f"role: {L.names[x]} is a {L.role.get(x)}"
            gave = {L.src[(x, e.id)][0] for e in L.evs(t, i, ("talk", "told"))
                    if (x, e.id) in L.src and L.src[(x, e.id)][2] == h}
            if not gave:
                return "not told then"
            why, found = self.find_claim(m.group("c"), h, h, before=i, every=True)
            if why is not None:
                return "claim: " + why
            return None if gave & set(found) else "claim: not the one passed then"

        # ------------------------------------------------------------------------------ a gift's cause
        def _gift(self, giver, getter, x, t, i):
            """ "X gave me ..." / "gave ... to X": the sealed cause (a give receipt, a gift deal: an offer that
            wanted nothing), with a thing handed held to its own receipt (sim_things: why "handed"); the sealed rule
            took any ok receipt of the giver's to the getter outside a list of actions for one, so a good's sale
            (buy_good, "bought good") read as "X gave me 1 hoe" at its hour."""
            def ok(e):
                d = e.data
                if e.kind == "receipt" and e.actor == giver and d.get("to") == getter and d.get("ok"):
                    if d.get("action") in ("give_food", "give_coin"):
                        w = "food" if d["action"] == "give_food" else "coin"
                        return d.get("why") != "paid" and x == f"{d.get(w)} {w}"
                    return d.get("why") == "handed"
                if e.kind == "deal" and d.get("from") == giver and d.get("to") == getter and d.get("ok") \
                        and d.get("move") == "offer" and B.empty(d.get("gets", {})):
                    return B.side_words(d["gives"]) in (x, None)
                return False
            return self._find(t, i, ("receipt", "deal"), ok)

        # ------------------------------------------------------------------------------ whom a claim is about
        def told_line(self, h, line, ctx):
            """ "- Day N: Y told me about S, whom I've never met: ..." and "People say about S, ...": S is the
            claim's doer (claims.line: names[c['by']]), and the clause is there wherever that one is still unmet in
            person at the prompt (sim_claims: c["by"] not in _met_in_person); the sealed rule held S only to never met,
            so a line about one villager read true of any other the holder had not met."""
            L, i = self.log, ctx["idx"]
            before = sum(v for (c, s), v in self.count.items() if c == "claim" and s != "lines")
            r = super().told_line(h, line, ctx)
            if sum(v for (c, s), v in self.count.items() if c == "claim" and s != "lines") > before:
                return r
            m = re.match(rf"^- Day \d+: (?:(?P<y>{self.NM}) told me|(?P<ps>People say))(?P<about> about (?P<s>{self.NM}), "
                         rf"whom I've never met)?(?:, as {self.NM} asked)?: (?P<c>.+)$", line)
            if m is None:
                return r
            if m.group("ps"):
                rs = sorted({(o, hh) for (eid, o, hh, yy, rl) in L.recv.get(h, ()) if eid < i and hh >= len(L.quote)})
                why, os_ = self.find_claim(m.group("c"), h, None, before=i, every=True, cands=rs)
                teller = None
            else:
                teller = L.ids[m.group("y")]
                why, os_ = self.find_claim(m.group("c"), h, None, teller=teller, before=i, first=False, every=True)
            bys = {f[1] for o in (os_ or ()) for f in L.claim_facts(o, 10 ** 12) if f[1] is not None}
            if why is not None or not bys:
                return r
            if m.group("about") and L.ids.get(m.group("s")) not in bys:
                self.bad("claim", "about_who", line, ctx, f"the claim is {sorted(L.names.get(b) for b in bys)}'s doing")
            elif not m.group("about") and all(b not in (h, teller) and not L.met(h, b, i) for b in bys):
                self.bad("claim", "about_missing", line, ctx, f"{sorted(L.names.get(b) for b in bys)} never met")
            else:
                self.cov["claim/about_who"] += 1
            return r

        def n_told_claim(self, h, t, i, m):
            L, y = self.log, self._id(m, "y")
            return super().n_told_claim(h, t, i, m) or self.about_said(h, i, m, [
                e for e in L.evs(t, i, ("talk", "told")) if (h, e.id) in L.src and L.src[(h, e.id)][2] == y
                and not (L.hearsay and L.src[(h, e.id)][1] >= len(L.quote))])

        def n_heard_say(self, h, t, i, m):
            L = self.log
            return super().n_heard_say(h, t, i, m) or self.about_said(h, i, m, [
                e for e in L.evs(t, i, ("talk",)) if (h, e.id) in L.src and L.src[(h, e.id)][1] >= len(L.quote)])

        def about_said(self, h, i, m, gave):
            """ "Y told me about S, whom I've never met: ..." and "heard people say about S, ...": S is the one who did
            what the claim says (sim_claims: the claim's `by`), not anyone never met (the sealed rule held S only to
            never met, so a note about one villager read true of any other the holder had not met); and the clause is
            there wherever that one was never met in person (_met_in_person: family, or a contact before the pass)."""
            L = self.log
            for e in gave:
                why, o = self.find_claim(m.group("c"), h, None, via=e.id, before=i, first=False, out_before=e.id)
                if why is not None or o is None:
                    continue
                bys = {f[1] for f in L.claim_facts(o, 10 ** 12) if f[1] is not None}
                if m.group("about") and bys and self._id(m, "s") not in bys:
                    return f"claim: about {m.group('s')}, but it is {sorted(L.names.get(b) for b in bys)}'s doing"
                teller = L.src[(h, e.id)][2]
                if not m.group("about") and bys and all(b not in (h, teller) and not L.met(h, b, e.id + 1)
                                                        for b in bys):
                    return f"claim: of {sorted(L.names.get(b) for b in bys)}, never met, without 'about X, whom I've never met'"
                self.cov["note/about_who"] += 1
                return None
            return None

        # ------------------------------------------------------------------------------ census, with owners
        def census(self, where, text, ctx, sentences=False):
            """The sealed census (each head, How-you-act line and Now sentence counted by its shape), each shape held
            to OWNERS: one no entry owns is unknown/<where>."""
            if sentences:
                masked = re.sub(r'"[^"\n]*"', lambda m: "\x00" * len(m.group(0)), text)
                cuts = [0] + [m.end() for m in re.finditer(r'(?<=[.!?])\s+(?=[A-Z"(\x00])', masked)] + [len(text)]
                parts = [text[a:b].strip() for a, b in zip(cuts, cuts[1:])]
            else:
                parts = [text.strip()]
            owners = self.__dict__.setdefault("owners", {})
            for part in parts:
                if not part:
                    continue
                k = (where, self.shape_of(part))
                self.shapes[k] += 1
                if k not in self.shape_sample:
                    self.shape_sample[k] = {"agent": ctx["agent"], "kind": ctx["kind"], "tick": ctx["tick"],
                                            "idx": ctx["idx"], "text": part[:400]}
                if k not in owners:
                    owners[k] = owner_of(*k)
                if owners[k] is None:
                    self.bad("unknown", where, part[:400], ctx, f"shape: {k[1][:200]}")
                else:
                    self.cov[f"census/{owners[k]}"] += 1

        def results(self):
            res = super().results()
            for cls in RULES:
                res["by_class"].setdefault(cls, {}).setdefault("lines", 0)
            return res

    class ModernMutator(B.Mutator):
        """The sealed self-test on the modern checker, with plants for every line it adds. Each of this tool's
        plants is a contradiction by construction (a line changed, dropped or added where the log, read for the
        plant, says otherwise) and is caught only where the rule of its own class reports it (PLANTS)."""

        def __init__(self, log, every):
            self.chk = Modern(log)
            self.every = every
            self.n = 0
            self.tried = collections.Counter()
            self.caught = collections.Counter()
            self.missed = collections.defaultdict(list)
            self.names = sorted(log.names.values())

        def run(self, prompt, agent, kind, tick, idx):
            # the sealed plants on the prompt as the sealed rules read it: no trade sides (F3b), a feel cause's day
            # as a day (a relative day of persistence's: its feel/when plant reads only a day's words)
            self.chk.prompt_now = prompt
            sealed = self.chk.trade_strip(prompt)
            if (self.chk.stakes.get("living") or {}).get("persistence"):
                sealed = self.chk.days_ago_text(sealed, tick)
            super().run(sealed, agent, kind, tick, idx)
            self.chk.prompt_now = prompt  # restore full prompt after sealed plants may have overwritten prompt_now
            if self.n % self.every == 0:  # the sealed stride: the prompts its own plants ran on
                self.modern_plants(prompt, agent, kind, tick, idx)

        def _plant(self, what, contradicts, fn, *x):
            """Try a plant of family `what` (where it contradicts the log): caught where the rule of the class its
            family names reports something it did not before."""
            if not contradicts:
                return
            C, rule = self.chk, what.split("/", 1)[0]

            def reported():
                return sum(v for (c, s), v in C.count.items() if c == rule and s != "lines")
            before = reported()
            C.cache.clear()
            C.seen.clear()
            fn(*x)
            self.tried[what] += 1
            if reported() > before:
                self.caught[what] += 1
            elif len(self.missed[what]) < 8:
                self.missed[what].append(repr(x[:4])[:300])

        def _control(self, what, fn, *x):
            """A control: a line said in other true words of the same fact (as the engine may say it), which the rule
            of its family must not report (`controls`: [flagged, tried], held to none flagged)."""
            C, rule = self.chk, what.split("/", 1)[0]
            ctl = self.__dict__.setdefault("controls", collections.defaultdict(lambda: [0, 0]))

            def reported():
                return sum(v for (c, s), v in C.count.items() if c == rule and s != "lines")
            before = reported()
            C.cache.clear()
            C.seen.clear()
            fn(*x)
            ctl[what][1] += 1
            if reported() > before:
                ctl[what][0] += 1
                if len(self.missed[what]) < 8:
                    self.missed[what].append(repr(x[:4])[:300])

        def _other(self, s, avoid):
            """A villager's name for a plant, by a hash of s (repeatable), of none of `avoid` (ids)."""
            L = self.chk.log
            names = [L.names[x] for x in sorted(L.names) if x not in avoid]
            return names[self._h(s) % len(names)] if names else None

        def modern_plants(self, prompt, agent, kind, tick, idx):
            C = self.chk
            C.log.sync(idx)
            ctx = {"agent": agent, "kind": kind, "tick": tick, "idx": idx}
            if kind == "choose":
                return self.choose_plants(prompt, agent, tick, idx)
            secs = {}
            for sec in re.split(r"\n\n(?=# )", prompt):
                head, _, body = sec.partition("\n")
                secs.setdefault(head, []).append(body)
            nowh = next((x for x in secs if x.startswith("# Now")), None)
            body = secs[nowh][0] if nowh else ""
            if body and C.live is not None:
                self.economy_plants(agent, body, ctx)
                self.here_plants(agent, body, ctx)
                self.state_plants(agent, body, ctx)
            if C.live is not None:
                if secs.get("# People I know"):
                    self.affinity_plants(agent, secs["# People I know"][0], ctx)
                if secs.get("# Today's plan"):
                    self.plan_plants(agent, secs["# Today's plan"][0], ctx)
                if secs.get("# My intentions"):
                    self.intent_plants(agent, secs["# My intentions"][0], ctx)
            if secs.get("# What I mean to do"):
                self.since_block_plants(agent, kind, secs["# What I mean to do"][0], ctx)
            if kind == "turn" and body:
                self.turn_plants(agent, body, ctx)
            elif kind in ("answer", "decide") and body:
                self.tail_between_plants(agent, kind, body, ctx)
            elif kind == "heard" and body:
                self.heard_plants(agent, body, ctx)
            # Engine 157's lines (and the E156-era ones first read with it)
            if "# Today" in secs:
                self.compact_plants(prompt, agent, kind, ctx)
            if secs.get("# What I believe"):
                self.kept_plants(agent, secs["# What I believe"][0], {**ctx, "prompt": prompt})
            if secs.get("# How I feel"):
                self.lifetime_plants(agent, kind, secs["# How I feel"][0], ctx, secs)
            if secs.get("# How you act") and kind == "turn":
                self.keep_plants(agent, kind, secs["# How you act"][0], ctx)
            if body and C.live is not None and kind == "answer":
                self.here_fact_plants(agent, kind, body, ctx)
                self.gate_plants(agent, body, {**ctx, "prompt": prompt})
            if kind == "turn" and C.live is not None and '"aim_on":"' in prompt:
                self.trade_plants(prompt, agent, kind, ctx)
            if " days ago)" in (secs.get("# How I feel") or [""])[0]:
                self.days_ago_plants(agent, kind, secs["# How I feel"][0], ctx, secs)
            if (C.stakes.get("living") or {}).get("persistence") and secs.get("# How I feel"):
                self.history_plants(agent, kind, secs["# How I feel"][0], ctx, secs)
            if "; I no longer mean to: " in prompt:
                self.trade_note_plants(agent, secs, ctx)
            if re.search(r" to the village |village granary| food at the market for | worked the ", prompt):
                self.civic_plants(agent, secs, ctx)
            if re.search(r" lit the hearth| the hearth was cold tonight", prompt):
                self.hearth_plants(agent, secs, ctx)

        # Engine 158 (F-C)
        def hearth_plants(self, h, secs, ctx):
            """Engine 158's hearth notes, each turned into another: a hearth lit with the household's own wood said as
            the shelf's and back, and a cold one said as lit. Each planted where the log holds no such fact, once per
            prompt and family."""
            C, L, i, nd = self.chk, self.chk.log, ctx["idx"], ctx["tick"] // TPD + 1
            f, done = L.family_of.get(h), set()

            def at(t, kind, fit):
                return any(fit(e) for e in L.evs(t, i, (kind,)))
            for head in ("# Today", "# Earlier"):
                for ln in [x for b in secs.get(head, []) for x in b.split("\n") if x]:
                    m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*)$", ln)
                    if not m:
                        continue
                    day, hh, mm, s = int(m.group(1) or nd), int(m.group(2)), int(m.group(3)), m.group(4)
                    t = B.tick_of(day, hh, mm)
                    shelf = at(t, "store_out", lambda e: e.data.get("why") == "hearth" and e.data.get("household") == f)
                    own = at(t, "spent", lambda e: e.data.get("on") == "hearth" and e.data.get("household") == f
                             and "store" not in e.data)
                    for fam, said, new, ok in (
                            ("note/hearth_shelf", "lit the hearth", "lit the hearth with wood from the village shelf",
                             not shelf),
                            ("note/hearth_own", "lit the hearth with wood from the village shelf", "lit the hearth",
                             not own),
                            ("note/hearth_cold", "the hearth was cold tonight", "lit the hearth", not own)):
                        if s == said and fam not in done:
                            done.add(fam)
                            self._plant(fam, ok, C.note, "note", h, new, day, hh, mm, ctx)

        # E2B
        def civic_plants(self, h, secs, ctx):
            """Engine 157's civic notes and claims, each with one fact changed: a gift to the village one more, or put
            into the other of chest and store; a sale of food for a coin more; work for someone else, or at the other
            source; work for the holder by someone else; a meal from the granary as the other kind (alms for kin,
            and back); a gift's claim naming another who saw it as the one there, a work claim's other source. Each
            planted where the log holds no such fact, once per prompt and family."""
            C, L, i, nd = self.chk, self.chk.log, ctx["idx"], ctx["tick"] // TPD + 1
            src = {"the tree": "the field plot", "the field plot": "the tree"}
            known = set(L.party.get(h, ())) | {o for _, o, *_ in L.recv.get(h, ())}
            done = set()

            def plant(fam, contradicts, fn, *x):
                if fam not in done:
                    done.add(fam)
                    self._plant(fam, contradicts, fn, *x)

            def at(t, kind, fit):
                return any(fit(e) for e in L.evs(t, i, (kind,)))
            for head in ("# Today", "# Earlier"):
                for ln in [x for b in secs.get(head, []) for x in b.split("\n") if x]:
                    m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*)$", ln)
                    if not m:
                        continue
                    day, hh, mm, s = int(m.group(1) or nd), int(m.group(2)), int(m.group(3)), m.group(4)
                    t, note = B.tick_of(day, hh, mm), (lambda fam, ok, new: plant(fam, ok, C.note, "note", h, new, day,
                                                                                   hh, mm, ctx))
                    g = re.match(r"^gave (\d+) (coin|food) to the village (chest|store)$", s)
                    if g:
                        n, good, into = int(g.group(1)), g.group(2), g.group(3)
                        note("note/civic_gift_count", not at(t, "chest_gift", lambda e: e.actor == h and e.data.get(
                            good) == n + 1), f"gave {n + 1} {good} to the village {into}")
                        note("note/civic_gift_into", True,
                             f"gave {n} {good} to the village {'store' if into == 'chest' else 'chest'}")
                    g = re.match(r"^sold (\d+) food at the market for (\d+) coin$", s)
                    if g:
                        n, c = int(g.group(1)), int(g.group(2))
                        note("note/civic_sold", not at(t, "receipt", lambda e: e.actor == h and e.data.get("action") ==
                                                       "sell_food" and e.data.get("food") == n and e.data.get("coin") ==
                                                       c + 1), f"sold {n} food at the market for {c + 1} coin")
                    g = re.match(rf"^worked (the tree|the field plot) for ({C.NM}): (\d+) food$", s)
                    if g and g.group(2) in L.ids:
                        w, b, n = g.group(1), L.ids[g.group(2)], int(g.group(3))
                        o = self._other(ln, {h, b})
                        note("note/civic_worked_for", bool(o) and not at(t, "produce", lambda e: e.actor == h and
                                                                         e.data.get("for") == L.ids[o]),
                             f"worked {w} for {o}: {n} food")
                        note("note/civic_worked_at", not at(t, "produce", lambda e: e.actor == h and
                                                            e.data.get("for") == b and
                                                            L.work_seen.get(e.id, (0, None))[1] == src[w]),
                             f"worked {src[w]} for {g.group(2)}: {n} food")
                    g = re.match(rf"^({C.NM}) worked (the tree|the field plot) for me$", s)
                    if g and g.group(1) in L.ids:
                        o = self._other(ln, {h, L.ids[g.group(1)]})
                        note("note/civic_worked_by", bool(o) and not any(
                            L.ev[x].kind == "produce" and L.ev[x].actor == L.ids[o] for x in known),
                             f"{o} worked {g.group(2)} for me")
                    for why, said, turned in (("alms", "ate from the village granary", "got 1 food from the village "
                                               "granary"), ("kin", "got 1 food from the village granary",
                                                            "ate from the village granary")):
                        if s == said:
                            note("note/civic_granary", not at(t, "store_out", lambda e: e.actor == h and e.data.get(
                                "why") == why), turned)
            for ln in [x for b in secs.get("# What I've been told", []) for x in b.split("\n") if x]:
                m = re.match(rf"^(?P<head>- Day \d+: (?:(?P<y>{C.NM}) told me[^:]*: )?)(?P<p>{C.NM}) (?P<c>gave \d+ "
                             rf"(?:coin|food) to the village in front of|worked (?P<w>the tree|the field plot) for) "
                             rf"(?P<to>me|{C.NM})$", ln)
                if not m or m.group("p") not in L.ids or (m.group("to") != "me" and m.group("to") not in L.ids):
                    continue
                p, y = L.ids[m.group("p")], L.ids.get(m.group("y"))
                if m.group("w") is None:  # a gift: another who saw it (else anyone else) named as there
                    saw = sorted({w for o in known if L.ev[o].kind == "chest_gift" and L.ev[o].actor == p
                                  for w in L.chest_seen.get(o, ())} - {h, p, y})
                    o = L.names[saw[0]] if saw else self._other(ln, {h, p, y})
                    plant("claim/civic_seen", bool(o), C.told_line, h, f"{m.group('head')}{m.group('p')} "
                          f"{m.group('c')} {o}", ctx)
                else:
                    w = src[m.group("w")]
                    plant("claim/civic_where", not any(L.ev[o].kind == "produce" and L.ev[o].actor == p and
                                                       L.work_seen.get(o, (0, None))[1] == w for o in known),
                          C.told_line, h, f"{m.group('head')}{m.group('p')} worked {w} for {m.group('to')}", ctx)

        # F3b
        def trade_plants(self, prompt, h, kind, ctx):
            """A turn's trade sides with one changed (turned the other way, another good, someone else), one taken
            out, all taken out, one added; the line's trade tail taken off, its line swapped for the other kind:
            each held to the state's trades (trade_want) and the line they owe."""
            C, L, t, i = self.chk, self.chk.log, ctx["tick"], ctx["idx"]
            sh, trade, rest = C.trade_split(prompt)
            want = C.trade_want(h) if C.trade_offers(prompt, kind) else []
            others = [o for o in rest if o != "none"]

            def side_of(o):
                m = re.match(rf"^selling (?P<n>{C.NM}) (?P<g>[a-z]+)$|^buying (?P<g2>[a-z]+) from (?P<n2>{C.NM})$", o)
                return None if m is None else ("sell", C.good_of_bare(m.group("g")), L.ids.get(m.group("n"))) \
                    if m.group("n") else ("buy", C.good_of_bare(m.group("g2")), L.ids.get(m.group("n2")))

            def said(x):
                from asiimov.goods import GOODS
                n, w = L.names[x[2]], GOODS[x[1]]["words"]["bare"]
                return f"selling {n} {w}" if x[0] == "sell" else f"buying {w} from {n}"

            def plant(fam, sides):
                new = prompt.replace(sh.group(0), '"aim_on":"' + "|".join(others + sides + ["none"]) + '"', 1)
                self._plant(fam, [side_of(o) for o in sides] != want, C.trade_check, new, h, kind, t, i)
            items = list((((C.live.state.get("stakes") or {}).get("goods") or {}).get("items") or {}))
            if trade:
                x = side_of(trade[0])
                if x is not None:
                    turned = ("buy" if x[0] == "sell" else "sell", x[1], x[2])
                    plant("trade/turned", [said(turned)] + trade[1:])
                    g2 = next((g for g in items if g != x[1]), None)
                    if g2 is not None:
                        plant("trade/good", [said((x[0], g2, x[2]))] + trade[1:])
                    o2 = C.log.ids.get(self._other(prompt, {h, x[2]}) or "")
                    if o2 is not None:
                        plant("trade/who", [said((x[0], x[1], o2))] + trade[1:])
                plant("trade/dropped", trade[1:])
                ln = next((y for y in prompt.split("\n") if y.startswith("- aim_on: ")), "")
                if ln.endswith(TRADE_TAIL):
                    self._plant("trade/tail", True, C.trade_check, prompt.replace(ln, ln[:-len(TRADE_TAIL)], 1),
                                h, kind, t, i)
                    swap = B.AIMON_LINE if not others else TRADE_LINE
                    self._plant("trade/line", True, C.trade_check, prompt.replace(ln, swap + TRADE_TAIL, 1),
                                h, kind, t, i)
            self._plant("trade/dropped_all", bool(want), C.trade_check, C.trade_strip(prompt), h, kind, t, i)
            if items:
                o3 = C.log.ids.get(self._other(prompt + "+", {h}) or "")
                if o3 is not None:
                    plant("trade/added", trade + [said(("sell", items[0], o3))])

        def days_ago_plants(self, h, kind, body, ctx, secs):
            """A feel cause's relative day one day further back: read as the day it names, the sealed rule's."""
            m = re.search(r"\((\d+) days ago\)", body)
            new = body.replace(m.group(0), f"({int(m.group(1)) + 1} days ago)", 1)
            self._plant("feel/days_ago", True, self.chk.feel, h, kind, new, ctx, secs)

        def history_plants(self, h, kind, body, ctx, secs):
            """A Why line of more causes than the sealed rule holds (persistence), its oldest taken out or moved to
            another time: what persistence keeps, read by history_peel."""
            for ln in body.split("\n"):
                whens = list(re.finditer(r"\((today at (\d\d):(\d\d)|yesterday|(\d+) days ago|on Day (\d+))\)"
                                         r"(?:; |\.$)", ln)) if ln.startswith("Why: ") else []
                if len(whens) < 3:
                    continue
                w = whens[0]
                moved = (f"(today at {(int(w.group(2)) + 1) % 24:02d}:{w.group(3)})" if w.group(2) else
                         "(today at 00:00)" if w.group(1) == "yesterday" else
                         f"({int(w.group(4)) + 1} days ago)" if w.group(4) else f"(on Day {int(w.group(5)) + 1})")
                for fam, new in (("feel/history_dropped", "Why: " + ln[w.end():]),
                                 ("feel/history_when", ln[:w.start(1) - 1] + moved + ln[w.end(1) + 1:])):
                    self._plant(fam, True, self.chk.feel, h, kind, body.replace(ln, new, 1), ctx, secs)
                return

        def trade_note_plants(self, h, secs, ctx):
            """F3b's note of an intention about a trade, ended: its count one more, its verb turned (sold for gave,
            bought for given), its villager someone else; each a note the log's ending and transfer don't hold."""
            from asiimov.goods import count_words
            C, nd = self.chk, ctx["tick"] // TPD + 1
            for head in ("# Today", "# Earlier"):
                for ln in [x for b in secs.get(head, []) for x in b.split("\n") if x]:
                    m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*); I no longer mean to: (.+)$", ln)
                    mt = m and re.match(rf"^(?:I (?P<v>sold|gave) (?P<b>{C.NM}) (?P<w>\d+ [a-z]+)|I bought (?P<w2>\d+ "
                                        rf"[a-z]+) from (?P<b2>{C.NM})|(?P<a>{C.NM}) gave me (?P<w3>\d+ [a-z]+))$",
                                        m.group(4))
                    gn = mt and C.good_of_count(mt.group("w") or mt.group("w2") or mt.group("w3"))
                    if not gn:
                        continue
                    day, hh, mm, said, do = int(m.group(1) or nd), int(m.group(2)), int(m.group(3)), m.group(4), \
                        m.group(5)
                    w = mt.group("w") or mt.group("w2") or mt.group("w3")
                    n = mt.group("b") or mt.group("b2") or mt.group("a")
                    turned = (said.replace("I sold ", "I gave ", 1) if mt.group("v") == "sold" else
                              said.replace("I gave ", "I sold ", 1) if mt.group("v") else
                              f"{n} gave me {w}" if mt.group("w2") else f"I bought {w} from {n}")
                    other = self._other(ln, {C.log.ids[n], h})
                    for fam, new in (("note/trade_count", said.replace(w, count_words(gn[0], gn[1] + 1), 1)),
                                     ("note/trade_verb", turned),
                                     ("note/trade_who", other and said.replace(n, other, 1))):
                        if new:
                            self._plant(fam, True, C.note, "note", h, f"{new}; I no longer mean to: {do}", day, hh, mm,
                                        ctx)
                    return

        # F5
        def economy_plants(self, h, body, ctx):
            C, L = self.chk, self.chk.log
            if "Food costs " not in body:
                return
            want = C.makers_want(h)
            m = C.rx.makers.search(body)
            if m is not None:
                got = m.group(0).strip()
                part = re.search(r"(?P<role>[a-z]+)s \((?P<list>[^)]*)\)", got)
                n = re.search(C.NM, part.group("list")) if part else None
                fake = self._other(got, {x for x in L.names if L.role.get(x) == part.group("role")}) if n else None
                if fake:  # a villager named as a maker of a trade not theirs
                    a, b = part.start("list") + n.start(), part.start("list") + n.end()
                    new = got[:a] + fake + got[b:]
                    self._plant("makers/fake", new != want, C.economy, h, body.replace(got, new, 1), ctx)
                mo = re.search(r" and (\d+) more\)", got)
                new = got[:mo.start(1)] + str(int(mo.group(1)) + 1) + got[mo.end(1):] if mo else \
                    got.replace(")", " and 1 more)", 1)
                self._plant("makers/count", new != want, C.economy, h, body.replace(got, new, 1), ctx)
                a = m.start() + (body[m.start()] == " ")
                self._plant("makers/dropped", bool(want), C.economy, h, cut_out(body, a, m.end()), ctx)
            m = C.rx.tithe.search(body)
            stake = (L.ev[0].data.get("population", {}).get("stakes") or {}).get("tithe")
            payer = L.role.get(h) not in ("child", "elder")
            if m is not None:
                r = int(m.group("r")) + 1
                new = body[:m.start("r")] + str(r) + body[m.end("r"):]
                right = bool(stake) and payer and (r, int(m.group("f"))) == (stake.get("rate_pct"), stake.get("free"))
                self._plant("tithe/rate", not right, C.economy, h, new, ctx)
                a = m.start() + (body[m.start()] == " ")
                self._plant("tithe/dropped", bool(stake) and payer, C.economy, h, cut_out(body, a, m.end()), ctx)
            elif stake and not payer:  # said to a child or an elder, who pays none
                k = body.find("\n", body.find("Food costs "))
                k = len(body) if k < 0 else k
                line = (f" At midnight the village chest takes {stake.get('rate_pct')} in 100 of the coin you hold over "
                        f"{stake.get('free')}.")
                self._plant("tithe/added", True, C.economy, h, body[:k] + line + body[k:], ctx)
            self.season_plants(h, body, ctx)
            self.commission_plants(h, body, ctx)

        # F8a
        def season_plants(self, h, body, ctx):
            """The season's day of the year one on, the share one more, the harvest's (or the winter's) days one more,
            and the sentence dropped where an Engine 157 economy line owes it."""
            C = self.chk
            m = C.rx.season.search(body)
            want = C.season_want(h, ctx["tick"])
            if m is None:
                return
            s = m.group("s")
            d = re.match(r"Season: day (\d+) of (\d+)", s)
            new = s[:d.start(1)] + str(int(d.group(1)) % int(d.group(2)) + 1) + s[d.end(1):]
            self._plant("season/day", new != want, C.economy, h, body.replace(s, new, 1), ctx)
            sh = re.search(r"(\d+)\.$", s) if "your share" in s else None
            if sh:
                new = s[:sh.start(1)] + str(int(sh.group(1)) + 1) + s[sh.end(1):]
                self._plant("season/share", new != want, C.economy, h, body.replace(s, new, 1), ctx)
            hv = re.search(r"(?:the harvest is in |, then |and for )(\d+)", s)
            if hv:
                new = s[:hv.start(1)] + str(int(hv.group(1)) + 1) + s[hv.end(1):]
                self._plant("season/harvest", new != want, C.economy, h, body.replace(s, new, 1), ctx)
            a = m.start("s")
            self._plant("season/dropped", bool(want) and C.engine >= SEASON_FROM, C.economy, h,
                        cut_out(body, a, m.end("s")), ctx)

        # K3
        def commission_plants(self, h, body, ctx):
            """The commission one coin more, the sentence dropped where a trader under the market stake is owed it,
            and said to one who is no trader."""
            C, L = self.chk, self.chk.log
            market, trader = C.stakes.get("market"), L.role.get(h) == "trader"
            m = C.rx.commission.search(body)
            if m is not None:
                c = int(m.group("c")) + 1
                self._plant("commission/rate", not (market and trader and c == market.get("commission")), C.economy,
                            h, body[:m.start("c")] + str(c) + body[m.end("c"):], ctx)
                a = m.start() + (body[m.start()] == " ")
                self._plant("commission/dropped", bool(market) and trader and not B.WORK_RX.search(body), C.economy,
                            h, cut_out(body, a, m.end()), ctx)
            elif market and not trader:
                k = body.find(" Food costs ")
                line = (f" At the market you get {market.get('commission')} coin for each meal sold while you are at "
                        "work there; there is no wage.")
                if k >= 0:
                    self._plant("commission/added", True, C.economy, h, body[:k] + line + body[k:], ctx)

        # F7
        def compact_plants(self, prompt, h, kind, ctx):
            """A compacted talk row (its first one in "# Today") with one talk more, with someone else, ending ten
            minutes later, or on another day: each where no K talks in a row of the log say it so."""
            C, L = self.chk, self.chk.log
            today = next((s for s in re.split(r"\n\n(?=# )", prompt) if s.startswith("# Today\n")), "")
            for ln in today.split("\n"):
                m = C.rx.compact.match(ln)
                if m is None:
                    continue
                nd = ctx["tick"] // TPD + 1
                day = int(m.group("d")) if m.group("d") else int(m.group("D")) if m.group("D") else \
                    nd - 1 if m.group("lead") == "yesterday" else nd
                t1 = B.tick_of(day, int(m.group("h1")), int(m.group("m1")))
                t2 = B.tick_of(day, int(m.group("h2")), int(m.group("m2")))
                k, b, pl = int(m.group("k")), L.ids[m.group("b")], m.group("pl")

                def fits(dy, a, z, n, who):
                    return C.compact_fits(C.talk_seq(h, dy - 1, ctx["idx"]), a, z, n, (who, pl))

                def plant(fam, new, contradicts):
                    self._plant(fam, contradicts, C.compact_peel, prompt.replace(ln, new, 1), h, kind, ctx["tick"],
                                ctx["idx"])
                plant("compact/count", ln[:m.start("k")] + str(k + 1) + ln[m.end("k"):],
                      not fits(day, t1, t2, k + 1, b))
                fake = self._other(ln, {b, h})
                if fake:
                    plant("compact/partner", ln[:m.start("b")] + fake + ln[m.end("b"):],
                          not fits(day, t1, t2, k, L.ids[fake]))
                z = t2 + 1
                plant("compact/last", ln[:m.start("h2")] + clock(z) + ln[m.end("m2"):],
                      z // TPD != t2 // TPD or not fits(day, t1, z, k, b))
                if day > 1:
                    new = f"- day {day - 1} " + ln[m.start("h1"):] if m.group("lead") is None or m.group("d") else None
                    if new:
                        plant("compact/day", new, not fits(day - 1, t1 - TPD, t2 - TPD, k, b))
                return

        # K2
        def kept_plants(self, h, body, ctx):
            """A heard kept word (its first line) said as from a teller who never passed it, to one the claims behind
            it never name, of a keeper no kept claim of whose the holder ever got, and beside broke: of its keeper."""
            C, L, i = self.chk, self.chk.log, ctx["idx"]
            for ln in body.split("\n"):
                m = C.rx.kept.match(ln)
                if m is None:
                    continue
                x = int(m.group("x"))
                words = {C.kept_words(h, r) for r, _ in C.kept_states(h, x, i) if r is not None}
                fake = self._other(ln, {L.ids[t] for _, t in words if t} | {h, x})
                if fake:
                    new = ln[:m.start("y")] + fake + ln[m.end("y"):] if m.group("y") else \
                        ln.replace("(people say)", f"(heard from {fake})")
                    self._plant("kept/teller", True, C.belief, h, new, ctx)
                vs = {v for v, t in words if t == m.group("y")}
                alt = next((v for v in ("me", "someone", *(L.names[o] for o in sorted(L.names) if o not in (h, x)))
                            if v not in vs), None)
                if alt:
                    self._plant("kept/victim", True, C.belief, h, ln[:m.start("v")] + alt + ln[m.end("v"):], ctx)
                keepers = {L.ev[r[1]].actor for r in L.recv.get(h, ()) if r[0] < i and L.ev[r[1]].kind == "kept"}
                other = self._other(ln, keepers | {h})
                if other:
                    self._plant("kept/who", True, C.belief, h, f"- kept:{L.ids[other]}: {other}" + ln[m.end("n"):], ctx)
                self._plant("kept/both", True, C.belief, h, ln,
                            {**ctx, "prompt": ctx.get("prompt", "")
                             + f"\n- broke:{x}: {m.group('n')} broke their word to me"})
                return

        # lifetime (persistence)
        def lifetime_plants(self, h, kind, body, ctx, secs):
            """A feel block's lifetime line (its first) with one gift more, or dropped where the log has it; where no
            block says one, one added where the log has none that way."""
            C, L, i = self.chk, self.chk.log, ctx["idx"]
            on = bool((C.stakes.get("living") or {}).get("persistence"))
            lines = body.split("\n")
            about = None
            for j, ln in enumerate(lines):
                ab = re.match(rf"^About (?P<x>{C.NM}): ", ln)
                if ab is not None:
                    about = L.ids[ab.group("x")]
                m = C.rx.lifetime.match(ln)
                if m is None or about is None:
                    continue
                n = L.names[about]
                want = {C.lifetimes.said(h, about, "you", n, i), C.lifetimes.said(about, h, n, "you", i)} - {None}
                new = self._bump_num(ln)
                self._plant("lifetime/count", new not in want, C.feel, h, kind,
                            "\n".join(lines[:j] + [new] + lines[j + 1:]), ctx, secs)
                self._plant("lifetime/dropped", on and ln in want, C.feel, h, kind,
                            "\n".join(lines[:j] + lines[j + 1:]), ctx, secs)
                return
            for j, ln in enumerate(lines):
                ab = re.match(rf"^About (?P<x>{C.NM}): ", ln)
                if ab is None:
                    continue
                x, n = L.ids[ab.group("x")], ab.group("x")
                new = f"Lifetime from you to {n} — gifts 1, loans 0, promises broken 0, made good 0."
                self._plant("lifetime/added", C.lifetimes.said(h, x, "you", n, i) != new or not on, C.feel, h, kind,
                            "\n".join(lines[:j + 1] + [new] + lines[j + 1:]), ctx, secs)
                return

        # the keep field
        def keep_plants(self, h, kind, body, ctx):
            """A turn's keep field dropped where the trigger is a promise's, and added where it is not."""
            C, L = self.chk, self.chk.log
            lines = body.split("\n")
            trs = [e for e in L.evs(ctx["tick"], ctx["idx"], ("trigger",)) if e.actor == h]
            promise = bool(trs) and trs[-1].data.get("kind") == "promise"
            if KEEP_FIELD in lines:
                self._plant("keep/dropped", promise, C.fields, h, kind, "\n".join(x for x in lines if x != KEEP_FIELD),
                            ctx)
                return
            j = next((k for k, x in enumerate(lines) if x.startswith("You only know what is written below")),
                     len(lines))
            new = []
            for x in lines[:j] + [KEEP_FIELD] + lines[j:]:
                if x.startswith("Reply with JSON only: ") and "}" in x:
                    x = x[:x.rfind("}")] + ',"keep":"yes|no"' + x[x.rfind("}"):]
                new.append(x)
            self._plant("keep/added", not promise, C.fields, h, kind, "\n".join(new), ctx)

        # HERE_FACT
        def here_fact_plants(self, h, kind, body, ctx):
            """An answer's " N is here." of one not here, and said of one here whom the holder has met."""
            C, L, live = self.chk, self.chk.log, self.chk.live
            a = live.state["agents"][h]
            occ = getattr(live, "_occupancy", {}) or {}
            present = {o for o in occ.get(a["place"], []) if o != h} if a["place"] is not None else set()
            m = C.rx.here_fact.search(body)
            if m is not None:
                fake = self._other(m.group(0), present | {h})
                if fake:
                    self._plant("here/fact_name", True, C.tail, h, kind, body[:m.start("x")] + fake + body[m.end("x"):],
                                ctx)
            met = [o for o in sorted(present) if L.met(h, o, ctx["idx"])]
            if met and (m is not None or self._h(body) % 4 == 0):  # a sample: answers are many
                o = met[self._h(body) % len(met)]
                self._plant("here/fact_met", True, C.tail, h, kind, body.rstrip() + f" {L.names[o]} is here.", ctx)

        # the Now's state facts
        def state_plants(self, h, body, ctx):
            C, L, live = self.chk, self.chk.log, self.chk.live
            st, a = live.state, live.state["agents"][h]
            for fam, rx, now in (("state/hunger", r"(?:^| )Hunger (\d+)/1000\.", a["needs"]["hunger"]),
                                 ("state/carry", r"(?:^| )You carry (\d+) food", a["inv"]["food"]),
                                 ("state/price", r"(?:^| )Food costs (\d+) coin", live._price())):
                m = re.search(rx, body)
                if m:
                    n = int(m.group(1)) + 1
                    self._plant(fam, n != now, C.state_facts, h, body[:m.start(1)] + str(n) + body[m.end(1):], ctx)
            m = re.search(r"(?:^| )You are at ([a-z_0-9]+)\.", body)
            if m:
                new = "market" if m.group(1) != "market" else "plaza"
                self._plant("state/place", new != a["place"], C.state_facts, h,
                            body[:m.start(1)] + new + body[m.end(1):], ctx)
            m = re.search(r"(?:^|(?<=\s))Your family: (?P<x>[^.\n]+)\.", body)
            kin = set(st["families"][a["family"]]["members"])
            n = re.search(C.NM, m.group("x")) if m else None
            fake = self._other(body, kin) if n else None
            if fake:  # someone not of the family named as family
                a_, b_ = m.start("x") + n.start(), m.start("x") + n.end()
                self._plant("state/family", True, C.state_facts, h, body[:a_] + fake + body[b_:], ctx)

        def affinity_plants(self, h, body, ctx):
            """People I know: the first line's affinity one off (state/affinity)."""
            C, rels = self.chk, self.chk.live.state["agents"][h]["relationships"]
            for line in body.split("\n"):
                m = re.match(rf"^- (?P<n>{C.NM})(?: \(#\d+\))?: affinity (?P<a>-?\d+)", line)
                if m and m.group("n") in C.log.ids:
                    rel, n = rels.get(str(C.log.ids[m.group("n")])), int(m.group("a")) + 1
                    self._plant("state/affinity", rel is None or rel["affinity"] != n, C.relnote, h,
                                line[:m.start("a")] + str(n) + line[m.end("a"):], ctx)
                    return

        def plan_plants(self, h, body, ctx):
            """Today's plan: its first block an hour later (state/plan)."""
            m = re.search(r"(?m)^- .+ (?P<s>\d\d):00-\d\d:00$", body)
            if m:
                new = body[:m.start("s")] + f"{(int(m.group('s')) + 1) % 24:02d}" + body[m.end("s"):]
                self._plant("state/plan", True, self.chk.plan_section, h, new, ctx)

        def intent_plants(self, h, body, ctx):
            """My intentions: its next step said as the one under way (state/intent), or else its first name another
            villager's."""
            C = self.chk
            m = re.match(r"(?P<g>- .*?: now )(?P<a>[^;\n]+); then (?P<b>[^,\n]+)(?P<rest>.*)$", body.strip(), re.S)
            if m and m.group("a") != m.group("b"):
                new = m.group("g") + m.group("b") + "; then " + m.group("a") + m.group("rest")
                return self._plant("state/intent", True, C.intent_section, h, new, ctx)
            n = re.search(C.NM, body)
            x = C.log.ids.get(n.group(0)) if n else None
            fake = self._other(body, {x}) if x is not None else None
            if fake:
                self._plant("state/intent", True, C.intent_section, h, body[:n.start()] + fake + body[n.end():], ctx)

        # who is here
        def here_plants(self, h, body, ctx):
            C, L, live = self.chk, self.chk.log, self.chk.live
            a = live.state["agents"][h]
            occ = getattr(live, "_occupancy", {}) or {}
            present = [o for o in occ.get(a["place"], []) if o != h] if a["place"] is not None else []
            lines = body.split("\n")
            j = next((k for k, ln in enumerate(lines[:3]) if ln.startswith("Here with you: ")), None)
            if j is not None:
                ln = lines[j]
                m = C.rx.life_here.match(ln)
                if m is None:
                    return
                more = int(m.group("more") or 0)
                listed = [] if m.group("list") == "nobody" else \
                    [L.ids[x.group("n")] for x in C.rx.person.finditer(m.group("list"))]
                new = (ln[:m.start("more")] + str(more + 1) + ln[m.end("more"):]) if m.group("more") else \
                    None if m.group("list") == "nobody" else ln[:-1] + " and 1 other."
                right = listed == present[:HERE_SHOWN] and more + 1 == max(0, len(present) - HERE_SHOWN)
                if new:
                    self._plant("here/life_more", not right, C.here, h, "\n".join(lines[:j] + [new] + lines[j + 1:]),
                                ctx)
                p = C.rx.person.search(m.group("list"))
                fake = self._other(ln, set(present) | {h}) if p else None
                if fake:  # someone not at the place named as here
                    a_, b_ = m.start("list") + p.start("n"), m.start("list") + p.end("n")
                    self._plant("here/life_name", True, C.here, h,
                                "\n".join(lines[:j] + [ln[:a_] + fake + ln[b_:]] + lines[j + 1:]), ctx)
                return
            m = C.rx.here.search(lines[0])
            if m is None:
                return
            text = m.group("list")
            crowd = re.fullmatch(r"(?P<n>\d+) people", text)
            mo = re.search(r" and (?P<n>\d+) others$", text)
            if text == "nobody":
                new, total = "1 people", 1
            elif crowd:
                new, total = f"{int(crowd.group('n')) + 1} people", int(crowd.group("n")) + 1
            else:
                shown = len(list(C.rx.person.finditer(text[:mo.start()] if mo else text))) or \
                    len(re.findall(r"#\d+ \(", text))
                k = int(mo.group("n")) + 1 if mo else 1
                new = (text[:mo.start("n")] + str(k) + text[mo.end("n"):]) if mo else text + " and 1 others"
                total = shown + k
            self._plant("here/count", total != len(present), C.here, h,
                        "\n".join([lines[0][:m.start("list")] + new + lines[0][m.end("list"):]] + lines[1:]), ctx)
            # the crowd's words (a list cut to nothing): a wrong count is caught, the right one is not (a control)
            crowd = [f"{len(present) + 1} people"] + ([f"{len(present)} people"] if present else [])
            for fam, words in zip(("here/people", "here/people_true"), crowd):
                new = "\n".join([lines[0][:m.start("list")] + words + lines[0][m.end("list"):]] + lines[1:])
                if fam.endswith("_true"):
                    self._control(fam, C.here, h, new, ctx)
                else:
                    self._plant(fam, True, C.here, h, new, ctx)

        # F3a, the aims block
        def since_block_plants(self, h, kind, mbody, ctx):
            C, L = self.chk, self.chk.log
            lines = mbody.split("\n")
            done = set()
            for j, ln in enumerate(lines):
                m = C.rx.aim_line.match(ln)
                if m is None or m.group("n") not in L.ids:
                    continue
                who, do = L.ids[m.group("n")], m.group("do")
                held = next((x for x in L.aims.get(h, []) if x["who"] == who and x["do"] == do), None)
                if held is None:
                    continue
                want = C.since_want(h, who, held["event"], ctx["tick"], ctx["idx"])
                said = m.group("since") or ""
                if said:
                    new = self._bump_num(said)
                    plants = [("since/block_changed", ln[:m.start("since")] + new if new else None,
                               bool(new) and new != want),
                              ("since/block_dropped", ln[:m.start("since")], bool(want))]
                else:
                    new = "; since then: they gave you 1 food (today at 00:00)"
                    plants = [("since/block_added", ln + new, new != want)]
                for fam, new_ln, contradicts in plants:
                    if fam not in done and new_ln is not None and contradicts:
                        done.add(fam)
                        self._plant(fam, True, C.meaning, h, kind, "\n".join(lines[:j] + [new_ln] + lines[j + 1:]),
                                    ctx)

        # F4 and F3a in a turn: its ledger line, its Why line
        def turn_plants(self, h, body, ctx):
            C, L = self.chk, self.chk.log
            lines = body.split("\n")
            a = next((j for j, ln in enumerate(lines) if ln.startswith("Right now: ")), None)
            b = next((j for j, ln in enumerate(lines) if ln.startswith("Why it is your turn: ")), None)
            if a is None or b is None or b < a:
                return
            why = lines[b]
            who = C.turn_who(why)
            mr = re.match(rf"^Why it is your turn: you last spoke with (?P<s>{C.NM}) at least a day ago\.$", why)
            if mr:  # proactive living's reconnect, said of someone else than the one its trigger is about
                trs = [e for e in L.evs(ctx["tick"], ctx["idx"], ("trigger",)) if e.actor == h]
                other = self._other(why, {h, L.ids[mr.group("s")]})
                if other is not None:
                    self._plant("life/reconnect_who", not trs or trs[-1].data.get("who") != L.ids[other], C.life, h,
                                "turn", "\n".join(lines[:b] + [why.replace(mr.group("s"), other, 1)] + lines[b + 1:]),
                                ctx)
            for j in range(a + 1, b):
                mb = C.rx.between.match(lines[j])
                if mb is None:
                    continue
                mo = re.search(C.NM, lines[j][mb.end():])
                o = L.ids[mo.group(0)] if mo else who
                if o is None or o != who:
                    break
                want = C.between_want(h, o, ctx["tick"], ctx["idx"])
                new = self._bump_num(mb.group(0))
                if new:
                    self._plant("between/turn_changed", new != want, C.life, h, "turn",
                                "\n".join(lines[:j] + [new + lines[j][mb.end():]] + lines[j + 1:]), ctx)
                rest = cut_out(lines[j], mb.start(), mb.end())
                self._plant("between/turn_dropped", bool(want), C.life, h, "turn",
                            "\n".join(lines[:j] + ([rest] if rest else []) + lines[j + 1:]), ctx)
                break
            ma = re.match(rf"^Why it is your turn: about (?P<s>{C.NM}), you meant to: (?P<d>.*) \(set (?:today at "
                          rf"\d\d:\d\d|yesterday|on Day \d+)\)(?P<since>; since then: .*?)?(?:, and [A-Z][^,;]*? is here "
                          rf"with you|\. [A-Z][^.;]*? is not here; you could go and find them)?\.$", why)
            mm = re.search(r"\(you meant to: (?P<d>.*?)(?P<since>; since then: .*)?\)\.$", why) if ma is None else None
            x = ma or mm
            if x is None or not x.group("since"):
                return
            who = L.ids[ma.group("s")] if ma else who
            held = next((y for y in L.aims.get(h, []) if y["who"] == who and y["do"] == x.group("d")), None)
            if held is None:
                return
            want = C.since_want(h, who, held["event"], ctx["tick"], ctx["idx"])
            said = x.group("since")
            new = self._bump_num(said)
            for fam, s2, contradicts in (("since/why_changed", new, bool(new) and new != want),
                                         ("since/why_dropped", "", bool(want))):
                if contradicts:
                    w2 = why[:x.start("since")] + s2 + why[x.end("since"):]
                    self._plant(fam, True, C.life, h, "turn", "\n".join(lines[:b] + [w2] + lines[b + 1:]), ctx)

        # F4 in an answer's or an offer's tail
        def tail_between_plants(self, h, kind, body, ctx):
            C, L = self.chk, self.chk.log
            sp = C.rx.speaker.search(body)
            if sp is None:
                return
            o = L.ids[sp.group("s")]
            want = C.between_want(h, o, ctx["tick"], ctx["idx"])
            m = C.rx.between.search(body)
            if m is not None:
                got = m.group(0)
                new = self._bump_num(got)
                if new:
                    self._plant("between/changed", new != want, C.tail, h, kind, body.replace(got, new, 1), ctx)
                day = got.replace("Today", "Yesterday", 1) if got.startswith("Today") else \
                    got.replace("Yesterday", "Today", 1)
                self._plant("between/day", day != want, C.tail, h, kind, body.replace(got, day, 1), ctx)
                self._plant("between/dropped", kind == "answer" and bool(want), C.tail, h, kind,
                            cut_out(body, m.start(), m.end()), ctx)
            else:
                new = "Today between you: they gave you 1 food (00:00); nothing else changed hands."
                k = body.find(" You answer ")
                k = len(body) if k < 0 else k
                self._plant("between/added", new != want, C.tail, h, kind, body[:k] + " " + new + body[k:], ctx)

        # G-a, G-b, G-c and contracts.py:747, in an answer's tail
        def gate_plants(self, h, body, ctx):
            """The gate's sentence, the note before it, a payment's line and an offer's refusal, each changed where the
            log says otherwise. The sentence dropped where each line it can answer was read as plain talk in a unified
            world (feel/gate_unified_dropped) or the engine couldn't hold the line (feel/gate_unheld_dropped); added
            where no line was read so (feel/gate_unified_added) or the reply may settle what is owed
            (feel/gate_settle_added). The note swapped for another, dropped, or added where the occasion holds none
            (unheld_note/swapped, dropped, added). A payment's count, its promise's goods or what is still owed one
            more, its form the other, or its payer another (typed_paid/pays, of, still, form, who). A refusal's reason
            another's, or the refusal dropped, where the world withholds the offer; one added where it withholds
            nothing or no offer with a promise stands (promise_refusal/reason, dropped, added)."""
            C, L, F, W = self.chk, self.chk.log, B.FEEL_NOTHING, self.chk.words
            ans = C.rx.answer_to.search(body)

            def add(b, s):  # a sentence said right after "You answer X now."
                return b[:ans.end()] + " " + s + b[ans.end():]
            pr = ctx.get("prompt") or C.prompt_now
            settle_what = C.settle_want(h)
            settle = bool(settle_what)
            occ = None if settle else C.gate_occasion(h, body)
            if F in body and occ is not None:
                self._plant("feel/gate_unheld_dropped", True, C.tail, h, "answer", body.replace(" " + F, "", 1), ctx)
            elif settle and F not in body and ans:
                self._plant("feel/gate_settle_added", True, C.tail, h, "answer", add(body, F), ctx)
            elif not settle and F in body and '"says":"..."' in pr:
                self._plant("feel/gate_settle_stray", True, C.tail, h, "answer", body.replace(" " + F, "", 1),
                            {**ctx, "prompt": pr.replace('"says":"..."', '"settle":"no|yes","says":"..."', 1)})
            if settle:
                new = self._bump_num(settle_what)
                old_mean = f'"settle":"yes" hands over the {settle_what} you owe them right now;'
                if new and old_mean in pr:
                    new_mean = f'"settle":"yes" hands over the {new} you owe them right now;'
                    self._plant("feel/gate_settle_what", True, C.tail, h, "answer", body,
                                {**ctx, "prompt": pr.replace(old_mean, new_mean, 1)})
            if not settle and L.unified and occ is None:
                before = C.gate_before(h, ctx)
                m, lines = C.gate_lines(h, body, ctx)
                if F in body and before is None and lines and all(p for _, p in lines):
                    self._plant("feel/gate_unified_dropped", True, C.tail, h, "answer", body.replace(" " + F, "", 1),
                                ctx)
                elif F not in body and ans and m is not None and not any(p for _, p in lines):
                    self._plant("feel/gate_unified_added", True, C.tail, h, "answer", add(body, F), ctx)
            # the note
            want = occ[3] if occ is not None else ""
            if want and want in body:
                other = next(x for x in W.notes if x != want and want not in x)
                self._plant("unheld_note/swapped", True, C.tail, h, "answer", body.replace(want, other, 1), ctx)
                self._plant("unheld_note/dropped", True, C.tail, h, "answer", body.replace(want, "", 1), ctx)
                self._plant("unheld_note/extra", True, C.tail, h, "answer", body + W.unheld["goods"], ctx)
            elif not want and F in body:
                self._plant("unheld_note/added", True, C.tail, h, "answer",
                            body.replace(" " + F, W.unheld["goods"] + " " + F, 1), ctx)
                self._plant("unheld_note/fragment", True, C.tail, h, "answer",
                            body + " No new promise was recorded from that line; nothing changed hands.", ctx)
                self._plant("typed_paid/lone_extra", True, C.tail, h, "answer",
                            body + " The other 1 coin is a gift.", ctx)
            # a payment
            for m in C.rx.paid.finditer(body):
                got = m.group(0)
                for g in ("pays", "whole", "of", "last", "still"):
                    if m.group(g):
                        new = self._bump_num(m.group(g))
                        fam = {"whole": "of", "last": "of"}.get(g, g)
                        if new:
                            planted = got[:m.start(g) - m.start()] + new + got[m.end(g) - m.start():]
                            self._plant(f"typed_paid/{fam}", True, C.tail, h, "answer", body.replace(got, planted, 1),
                                        ctx)
                if m.group("still"):  # the last of it, where they still owe some
                    last = got[:m.start("of") - m.start() - len("toward the ")] + \
                        f"the last of the {m.group('of')} they owed you."
                    self._plant("typed_paid/form", True, C.tail, h, "answer", body.replace(got, last, 1), ctx)
                x = L.ids[m.group("x")]
                fake = self._other(got, {h, x} | {g for g, t in L.paid_to if t == h})
                if fake:
                    self._plant("typed_paid/who", True, C.tail, h, "answer",
                                body.replace(got, got.replace(m.group("x"), fake, 1), 1), ctx)
                real_other = next((g for g, t in L.paid_to if t == h and g != x), None)
                if real_other is not None:
                    self._plant("typed_paid/other_payer", True, C.tail, h, "answer",
                                body.replace(got, got.replace(m.group("x"), L.names[real_other], 1), 1), ctx)
            if not C.rx.paid.search(body):
                mg = re.search(rf"(?:^|(?<= ))(?P<x>{C.NM}) handed you (?P<n>\d+) (?P<g>food|coin) just now\.", body)
                if mg:
                    n, g = int(mg.group("n")), mg.group("g")
                    fake_paid = (f"{mg.group('x')} paid you {n} {g} just now, toward the {n + 1} {g} they owe you; "
                                 f"they still owe you 1 {g}.")
                    self._plant("typed_paid/plain_gift", True, C.tail, h, "answer",
                                body[:mg.start("x")] + fake_paid + body[mg.end():], ctx)
            # a refusal
            off = C.answer_occasion(h)[0].get("offer")
            r = C.rx.refusal.search(body)
            if r is not None and off and off.get("later"):
                reasons = [*W.later_why.values(), *W.offer_why.values()]
                other = next(x for x in reasons if x != r.group("r"))
                self._plant("promise_refusal/reason", True, C.tail, h, "answer",
                            body.replace(r.group(0), f" You can't agree to this, as {other}. Tell them no.", 1), ctx)
                self._plant("promise_refusal/dropped", True, C.tail, h, "answer", body.replace(r.group(0), "", 1), ctx)
            elif r is None and ans and (F in body or off and off.get("later")):  # a plain talk's tail, or a promise's
                live, why = C.live, None
                if off and off.get("later"):
                    sp, a = live.state["agents"][C.answer_occasion(h)[0]["who"]], live.state["agents"][h]
                    why = live._offer_limit(sp, a, off["gives"], off["gets"]) or live._later_limit(sp, a, off["later"])
                if why is None:  # the world withholds nothing (where it withholds, a missing refusal is reported)
                    self._plant("promise_refusal/added", True, C.tail, h, "answer",
                                add(body, "You can't agree to this, as you are on bad terms with them. Tell them no."),
                                ctx)

        # F6
        def heard_plants(self, h, body, ctx):
            C, L, t = self.chk, self.chk.log, ctx["tick"]
            f = C.heard_facts(h, body, ctx["idx"])
            if f is None:
                return
            told = f.spoken + f.came
            tellers = {y for y, _ in told} | {h}
            m = C.rx.heard.search(body)
            if m is not None:
                got, x = m.group(0), L.ids[m.group("x")]
                fake = self._other(got, tellers)
                if fake:
                    self._plant("heard/teller", True, C.tail, h, "heard",
                                body.replace(got, got.replace(m.group("x"), fake, 1), 1), ctx)
                times = {heard_when(tk, t) for y, tk in told if y == x}
                when = next((w for w in ("at 00:00", "at 23:50", "yesterday", f"on Day {max(1, t // TPD - 1)}")
                             if w not in times), None)
                if when:
                    self._plant("heard/when", True, C.tail, h, "heard",
                                body.replace(got, got.replace(m.group("when"), when, 1), 1), ctx)
                self._plant("heard/dropped", bool(f.spoken), C.tail, h, "heard", cut_out(body, m.start(), m.end()),
                            ctx)
            else:
                fake = self._other(body, tellers)
                k = next((body.find(s) for s in (" You know ", " You have never met ") if s in body), -1)
                self._plant("heard/added", bool(fake) and k >= 0, C.tail, h, "heard",
                            body[:k] + f" You heard this already, from {fake} at 00:00." + body[k:], ctx)

        # the goods choose call
        def choose_plants(self, prompt, h, tick, idx):
            C, live = self.chk, self.chk.live
            if live is None:
                return
            inv = live.state["agents"][h]["inv"]
            m = re.search(r"\nYou hold (\d+) coin and (\d+) food\.\n", prompt)
            if m:
                self._plant("choose/holds", int(m.group(1)) + 1 != inv["coin"], C.choose,
                            prompt[:m.start(1)] + str(int(m.group(1)) + 1) + prompt[m.end(1):], h, tick, idx)
            m = re.search(r"\nOne unit of (?P<g>[a-z]+) costs (?P<p>\d+) coin in the village today\.\n", prompt)
            if m and hasattr(live, "_good_price"):
                p = live._good_price(C.good_of_bare(m.group("g")))
                self._plant("choose/price", p is not None and int(m.group("p")) + 1 != p, C.choose,
                            prompt[:m.start("p")] + str(int(m.group("p")) + 1) + prompt[m.end("p"):], h, tick, idx)
            m = re.search(rf"\n(?P<x>{C.NM}(?:, {C.NM})*) (?:is|are) sick at home and the house has no ", prompt)
            if m:  # someone not sick of the family said to be the one sick at home
                st = live.state
                fam = st["families"][st["agents"][h]["family"]]["members"]
                ill = (st.get("sick") or {}).get("ill", {})
                fake = self._other(m.group(0), {x for x in fam if str(x) in ill})
                if fake:
                    self._plant("choose/sick_names", True, C.choose, prompt[:m.start("x")] + fake + prompt[m.end("x"):],
                                h, tick, idx)

    Modern.Log = ModernLog  # the log a world's checker reads (Hooks)
    return Ledger, Modern, ModernMutator


# --------------------------------------------------------------------------------------------------- the hooks
class Hooks:
    """The world's prompts, read as they are built. Wraps the prompt builders (Sim's and the voice's
    assemble_prompt, sim_choose's, the decide builders, sim_living.life_prompt), interpret's filing, Sim._request
    (the view and parents a request's prompts are built from, held while it is made: an answer's occasion is there,
    G-b), the world's first Sim and its final replay; every wrapper is put back on exit. The interpret filing is
    wrapped with the engine's own signature (speaker, listener, eid, line, attempt, agent, tapped=None,
    record_said=True): the sealed wrapper took 7 arguments, and Engine 134's `tapped` made every filing a TypeError."""

    def __init__(self, B, P, stakes, mutate, classes):
        self.B, self.P, self.stakes, self.every = B, P, stakes, mutate
        self.Ledger, self.Modern, self.ModernMutator = classes
        self.cap = {"sim": None, "on": True, "chk": None, "mut": None}
        self.saved = []

    def _set(self, obj, name, value):
        self.saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def __enter__(self):
        from asiimov import sim as S, sim_voice as V, sim_talk as T, memory as M, persist as PS
        from asiimov import sim_living as LV, sim_interpret as SIN, sim_choose as CH
        from asiimov import claims as CR, contracts as CT, invariants as INV, sim_base as SBM, verbs as VBQ
        from asiimov import own_acts as OA
        B, cap = self.B, self.cap
        B.QUOTE["ends"] = tuple(getattr(VBQ, "QUOTE_END", B.QUOTE["ends"]))
        B.OWN["on"] = hasattr(CT, "PROMISES_SHOWN")
        B.TALK["say_max"] = SBM.SAY_MAX
        B.VOIDS["on"] = hasattr(INV, "_voids")
        B.SAYBACK["on"] = hasattr(CT, "SAYBACK_TURN")
        B.REFUSED["on"] = hasattr(CR, "refused_x")
        B.OWN["acts"], B.OWN["cap"] = bool(OA.OWN_ACTS), OA.OWN_SHOWN
        self.S = S
        self.flown = S.FLOWN
        self._set(S, "FLOWN", S.FLOWN)
        stakes = self.stakes
        if stakes:
            start0 = PS.start
            self._set(PS, "start", lambda *x, **k: start0(*x, **{**k, **stakes}))
        init0 = S.Sim.__init__
        hooks = self

        def init(sim, *x, **k):
            init0(sim, *x, **k)
            if cap["on"] and cap["sim"] is None:  # the world's own Sim (a replay's are left alone)
                cap["sim"] = sim
                price0 = (sim.state.get("stall") or {}).get("price")
                cap["chk"] = hooks.Modern(hooks.Modern.Log(sim.events, sim.events[0], price0))
                cap["chk"].live = sim
                if hooks.every:
                    cap["mut"] = hooks.ModernMutator(cap["chk"].log, hooks.every)
                    cap["mut"].chk.live = sim
        self._set(S.Sim, "__init__", init)
        req0 = S.Sim._request

        def request(sim, a, kind, view, parents, *x, **k):
            # the view and parents a mind request is built from, held while its prompts are (G-b, contracts.py:747:
            # an answer's occasion lives there by then, the listener's own taken by Sim._maybe_deliberate)
            if not (cap["on"] and sim is cap["sim"]):
                return req0(sim, a, kind, view, parents, *x, **k)
            chks = [c for c in (cap["chk"], cap["mut"].chk if cap["mut"] is not None else None) if c is not None]
            for c in chks:
                c.request_now = (a["id"], kind, view, list(parents or ()))
            try:
                return req0(sim, a, kind, view, parents, *x, **k)
            finally:
                for c in chks:
                    c.request_now = None
        self._set(S.Sim, "_request", request)

        def wrap(fn, name):
            def w(agent, *x, **k):
                r = fn(agent, *x, **k)
                sim = cap["sim"]
                if cap["on"] and sim is not None and agent is sim.state["agents"][agent["id"]]:
                    kind = x[1] if name == "assemble_prompt" else "decide"
                    tick, idx = sim.state["tick"], len(sim.events)
                    cap["chk"].check(r[0], agent["id"], kind, tick, idx)
                    if cap["mut"] is not None:
                        cap["mut"].run(r[0], agent["id"], kind, tick, idx)
                return r
            return w
        for mod in (S, V, CH):
            self._set(mod, "assemble_prompt", wrap(M.assemble_prompt, "assemble_prompt"))
        for mod in (S, T):
            self._set(mod, "assemble_decide", wrap(M.assemble_decide, "assemble_decide"))
        self._set(LV, "life_prompt", wrap(LV.life_prompt, "assemble_prompt"))
        file0, said0 = SIN.Interpret._interp_file, SIN.Interpret._interp_said
        pending = []

        def interp_file(sim, speaker, listener, eid, line, attempt, agent, tapped=None, record_said=True):
            if not (cap["on"] and sim is cap["sim"]):
                return file0(sim, speaker, listener, eid, line, attempt, agent, tapped, record_said)
            wide = list(getattr(sim, "_interp_now", ()))
            cap["filing"] = True
            try:
                r = file0(sim, speaker, listener, eid, line, attempt, agent, tapped, record_said)
            finally:
                cap["filing"] = False
            chk, idx, tick = cap["chk"], len(sim.events), sim.state["tick"]
            f = (sim.state.get("interpreting") or {}).get(str(eid))
            now = list(getattr(sim, "_interp_now", ()))
            req = json.loads(f["req"]) if f is not None else \
                {"prompt": now[-1].prompt} if len(now) > len(wide) else None  # sayback: filed for this commit
            if req is None:
                chk.bad("interp", "not_filed", str(eid), {"agent": listener["id"], "kind": "interpret", "tick": tick,
                                                          "idx": idx})
            else:
                chk.interp_check(req["prompt"], speaker["id"], listener["id"], eid, tick, idx)
                if cap["mut"] is not None:
                    cap["mut"].interp_run(req["prompt"], speaker["id"], listener["id"], eid, tick, idx)
            for x in pending:
                chk.log.interp_said(*x)
            pending.clear()
            return r

        def interp_said(sim, a, b, words):
            r = said0(sim, a, b, words)
            if cap["on"] and sim is cap["sim"]:
                eid = next((e.id for e in reversed(sim.events[-400:]) if e.actor == a["id"]
                            and e.data.get("with") == b["id"]
                            and (e.kind == "said" and e.data.get("text") == words
                                 or e.kind == "reply" and e.data.get("says") == words)), None)
                if eid is None:
                    cap["chk"].bad("interp", "said_unlogged", words[:120], {"agent": a["id"], "kind": "interpret",
                                                                            "tick": sim.state["tick"],
                                                                            "idx": len(sim.events)})
                elif cap.get("filing"):
                    pending.append((a["id"], b["id"], eid))  # after the filing's own check reads Earlier
                else:
                    cap["chk"].log.interp_said(a["id"], b["id"], eid)
            return r
        self._set(SIN.Interpret, "_interp_file", interp_file)
        self._set(SIN.Interpret, "_interp_said", interp_said)
        # Engine 157 (E2B): who was beside a gift to the village, and whether the one work was done for was there and
        # awake, as each act lands: the world's own state then, which the log does not keep (ModernLog reads them)
        from asiimov import sim_player as SPL, sim_work as SW
        from asiimov.goods import SOURCE_WORDS
        if hasattr(SPL.Player, "_do_give_chest"):
            give0 = SPL.Player._do_give_chest

            def give_chest(sim, a, eid, action, target):
                n0 = len(sim.events)
                r = give0(sim, a, eid, action, target)
                if cap["on"] and sim is cap["sim"]:
                    for e in sim.events[n0:]:
                        if e.kind == "chest_gift":
                            cap["chk"].log.chest_seen[e.id] = {
                                w["id"] for w in sim.state["agents"]
                                if w["id"] != a["id"] and not w["asleep"] and sim._near(a, w)}
                return r
            self._set(SPL.Player, "_do_give_chest", give_chest)
        if hasattr(SW.Work, "_worked_for"):
            worked0 = SW.Work._worked_for

            def worked_for(sim, a, r, food, step):
                n0 = len(sim.events)
                out = worked0(sim, a, r, food, step)
                if cap["on"] and sim is cap["sim"]:
                    b = sim.state["agents"][step["for"]]
                    for e in sim.events[n0:]:
                        if e.kind == "produce" and e.data.get("for") == b["id"]:
                            cap["chk"].log.work_seen[e.id] = (not b["asleep"] and sim._near(a, b),
                                                              SOURCE_WORDS[r["kind"]]["name"])
                return out
            self._set(SW.Work, "_worked_for", worked_for)
        if self.P is not None:
            rep0 = self.P.replay

            def rep(evs):
                cap["on"] = False
                try:
                    return rep0(evs)
                finally:
                    cap["on"] = True
            self._set(self.P, "replay", rep)
        return self

    def __exit__(self, *exc):
        for obj, name, value in reversed(self.saved):
            setattr(obj, name, value)
        self.saved.clear()
        return False


# --------------------------------------------------------------------------------------------------- running
def world_name(seed, mind, arm):
    return f"{seed}-{mind}-{arm}"


def summarize(chk, mut):
    """A world's counts, whys, samples, shapes and (in a self-test) its plants."""
    res = chk.results()
    out = {"by_class": res["by_class"], "whys": res["whys"], "info": res["info"], "cover": res["cover"],
           "shapes": res["shapes"],
           "samples": {f"{c}/{s}": [{k: v for k, v in x.items() if k != "key"} for x in xs]
                       for (c, s), xs in chk.samples.items()},
           "shape_samples": {f"{w}|{sh}": x for (w, sh), x in chk.shape_sample.items()}}
    if mut is not None:
        mut.sayback_plants()
        mut.quote_plants()
        out["mutations"] = {k: [mut.caught[k], n] for k, n in sorted(mut.tried.items())}
        out["controls"] = {k: list(v) for k, v in sorted(getattr(mut, "controls", {}).items())}
        out["mutations_missed"] = dict(mut.missed)
    return out


def run_world(set_name, job, seed, mind, arm, mutate, checkout, agents, days):
    """One world of a set, in this process: its row (the world script's own facts and the checker's)."""
    spec = SETS[set_name]
    B = load_kit_module(BASE_TOOL, "c1_sealed")
    P = load_kit_module(spec["world"], "c1_world")
    sys.path.insert(0, checkout)
    P.load(checkout)
    import asiimov
    assert os.path.abspath(asiimov.__file__).startswith(os.path.abspath(checkout) + os.sep), asiimov.__file__
    from asiimov import sim as S
    t0 = time.time()
    with Hooks(B, P, {"living": spec["living"]}, mutate, make_classes(B)) as hooks:
        w = P.world(seed, agents, days, mind, hooks.flown if arm == "fly" else ("plan", "reflect"))
        chk, mut = hooks.cap["chk"], hooks.cap["mut"]
        res = summarize(chk, mut)
        if os.environ.get("C1_EVENTS"):  # the world's whole log, to read a finding against (--log reads it back)
            with open(os.environ["C1_EVENTS"], "w") as f:
                for e in hooks.cap["sim"].events:
                    f.write(json.dumps({"id": e.id, "tick": e.tick, "kind": e.kind, "origin": e.origin,
                                        "actor": e.actor, "data": e.data, "parents": e.parents, "mind": e.mind}) + "\n")
    errors = w["errors"]
    return {"set": set_name, "job": job, "world": world_name(seed, mind, arm), "seed": seed, "mind": mind, "arm": arm,
            "engine": S.ENGINE_VERSION, "ticks": w["ticks"], "events": w["events"], "replay": w["replay"],
            "invariant_breaches": w["invariant_breaches"],
            "errors": sum(errors.values()) if isinstance(errors, dict) else len(errors) if isinstance(errors, list)
            else int(errors or 0), "errors_by": errors if isinstance(errors, dict) else {},
            "after_now": w["times"].get("after_now", 0), "mutate": mutate, **res, "wall_s": round(time.time() - t0, 1)}


def run_log(path, checkout, mutate=0):
    """An existing world's log, replayed (no model is called) with every prompt the replay builds read; with
    `mutate`, the self-test's plants on every `mutate`-th prompt too (a keyed world's lines no set's world says)."""
    import gzip
    B = load_kit_module(BASE_TOOL, "c1_sealed")
    sys.path.insert(0, checkout)
    from asiimov.events import Event
    from asiimov.minds import ReplayDivergence
    from asiimov.replay import replay
    from asiimov import sim as S
    with (gzip.open(path, "rt") if path.endswith(".gz") else open(path)) as f:
        events = [Event(**json.loads(ln)) for ln in f if ln.strip()]
    t0 = time.time()
    with Hooks(B, None, {}, mutate, make_classes(B)) as hooks:
        try:  # the engine's own replay: every event it makes is held to the log's (minds.ReplayMind, expected=)
            sim = replay(events)
            same = len(sim.events) == len(events) and all(a.to_json() == b.to_json()
                                                          for a, b in zip(sim.events, events))
            status = "identical" if same else "differs"
        except ReplayDivergence as ex:
            status = f"differs: {str(ex)[:300]}"
        chk = hooks.cap["chk"]
        res = summarize(chk, hooks.cap["mut"]) if chk is not None else {
            "by_class": {}, "whys": {}, "info": {}, "cover": {}, "shapes": {}, "samples": {}, "shape_samples": {}}
    return {"set": "log", "job": os.path.basename(path), "world": path, "engine": S.ENGINE_VERSION,
            "ticks": events[-1].tick, "events": len(events), "replay": status,
            "invariant_breaches": 0, "invariants_run": False,  # a log's replay holds events, not the tick invariants
            "errors": 0, "errors_by": {}, "after_now": 0, "mutate": mutate, **res,
            "wall_s": round(time.time() - t0, 1)}


def plan_runs(sets, job=None, seeds=None, minds=None, arms=None):
    out = []
    for s in sets:
        for name, j in SETS[s]["jobs"].items():
            if job and name != job:
                continue
            for seed in seeds or j["seeds"]:
                for mind in minds or j["minds"]:
                    for arm in arms or j["arms"]:
                        out.append({"set": s, "job": name, "seed": seed, "mind": mind, "arm": arm,
                                    "mutate": j["mutate"]})
    return out


def worker(spec_json):
    spec = json.loads(spec_json)
    tmp = spec["tmp"]
    os.makedirs(tmp, exist_ok=True)
    tempfile.tempdir = tmp  # the world script's own temp dirs (pre70-*, sandbox-*), removed by the parent
    try:
        row = run_world(spec["set"], spec["job"], spec["seed"], spec["mind"], spec["arm"], spec["mutate"],
                        spec["checkout"], spec["agents"], spec["days"])
    except BaseException as ex:  # noqa: BLE001 - a crashed world is a row, not a lost one
        import traceback
        row = {"set": spec["set"], "job": spec["job"], "world": world_name(spec["seed"], spec["mind"], spec["arm"]),
               "crashed": f"{type(ex).__name__}: {ex}", "traceback": traceback.format_exc()[-4000:]}
    with open(spec["result"], "w") as f:
        json.dump(row, f)


def aggregate(rows):
    """Totals by set, by class, and every world's own counts."""
    sets = collections.OrderedDict()
    for r in rows:
        st = sets.setdefault(r["set"], {"worlds": 0, "replay": collections.Counter(), "invariant_breaches": 0,
                                        "errors": 0, "crashed": [], "by_class": collections.Counter(),
                                        "lines": collections.Counter(), "mutations": {}, "missed": {},
                                        "controls": {}})
        st["worlds"] += 1
        if "crashed" in r:
            st["crashed"].append(f"{r['job']}/{r['world']}: {r['crashed']}")
            continue
        st["replay"][r["replay"]] += 1
        st["invariant_breaches"] += r["invariant_breaches"] if isinstance(r["invariant_breaches"], int) \
            else len(r["invariant_breaches"])
        st["errors"] += r["errors"]
        for cls, subs in r["by_class"].items():
            for sub, n in subs.items():
                (st["lines"] if sub == "lines" else st["by_class"])[f"{cls}/{sub}" if sub != "lines" else cls] += n
        for k, (c, n) in r.get("mutations", {}).items():
            m = st["mutations"].setdefault(k, [0, 0])
            m[0] += c
            m[1] += n
        for k, (f, n) in r.get("controls", {}).items():
            c = st["controls"].setdefault(k, [0, 0])
            c[0] += f
            c[1] += n
        for k, v in r.get("mutations_missed", {}).items():
            st["missed"].setdefault(k, []).extend(v[:2])
    out = {}
    for s, st in sets.items():
        bad = {k: v for k, v in sorted(st["by_class"].items()) if v and not k.startswith("known/")}
        known = {k: v for k, v in sorted(st["by_class"].items()) if v and k.startswith("known/")}
        muts = {k: v for k, v in sorted(st["mutations"].items())}
        ours = {k: v for k, v in muts.items() if k.startswith(PLANTS)}
        out[s] = {"worlds": st["worlds"], "replay": dict(st["replay"]), "invariant_breaches": st["invariant_breaches"],
                  "errors": st["errors"], "crashed": st["crashed"], "bad": bad, "bad_total": sum(bad.values()),
                  "known": known, "lines": dict(sorted(st["lines"].items())), "mutations": muts,
                  "mutations_missed": {k: v for k, v in st["missed"].items()
                                       if k in st["controls"] or muts.get(k, [0, 0])[0] < muts.get(k, [0, 0])[1]},
                  "plants_caught": all(c == n for c, n in ours.values()),
                  "controls": dict(sorted(st["controls"].items())),
                  "passed": not st["crashed"] and set(st["replay"]) <= {"identical"} and not st["invariant_breaches"]
                  and not st["errors"] and not bad and all(c == n for c, n in ours.values())
                  and not any(f for f, _ in st["controls"].values())}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--set", choices=[*SETS, "all"], help="a standing set (or all three)")
    ap.add_argument("--job", help="one job of the set (small36, small34, mutate34)")
    ap.add_argument("--seeds", type=int, nargs="+")
    ap.add_argument("--minds", nargs="+", choices=["stub", "hears", "fake"])
    ap.add_argument("--arms", nargs="+", choices=["fly", "block"])
    ap.add_argument("--mutate", type=int, help="the self-test's stride, for every world run (a job's own otherwise)")
    ap.add_argument("--log", help="an existing world's events.jsonl, read by replay")
    ap.add_argument("--checkout", default=ROOT)
    ap.add_argument("--agents", type=int, default=SMALL["agents"])
    ap.add_argument("--days", type=int, default=SMALL["days"])
    ap.add_argument("--jobs", type=int, default=max(1, min(6, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--out", help="where the rows, samples and summary go (a temp dir, removed, if not given)")
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    ap.add_argument("--worker", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    sys.dont_write_bytecode = True
    if a.worker:
        return worker(a.worker)
    checkout = os.path.abspath(a.checkout)
    skipped = []
    if a.log:
        row = run_log(a.log, checkout, a.mutate or 0)
        rows = [row]
    else:
        if not a.set:
            ap.error("--set or --log")
        sets = list(SETS) if a.set == "all" else [a.set]
        skipped = [s for s in sets if not capable(SETS[s].get("needs"), checkout)]
        runs = plan_runs([s for s in sets if s not in skipped], a.job, a.seeds, a.minds, a.arms)
        if a.mutate is not None:
            for r in runs:
                r["mutate"] = a.mutate
        rows = run_parallel(runs, checkout, a.agents, a.days, a.jobs, a.out)
    summary = {"engine": next((r.get("engine") for r in rows if r.get("engine")), None),
               "head": git_head(checkout), "tool_sha256": sha256(os.path.abspath(__file__))[:16],
               "pins": {k: v[:16] for k, v in PINS.items()}, "skipped": skipped, "sets": aggregate(rows)}
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "summary.json"), "w") as f:
            json.dump(summary, f, indent=1)
        with open(os.path.join(a.out, "worlds.jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps({k: v for k, v in r.items() if k not in ("shapes", "shape_samples")}) + "\n")
        census = collections.Counter()
        samples = {}
        for r in rows:
            for k, n in r.get("shapes", {}).items():
                census[k] += n
            for k, x in r.get("shape_samples", {}).items():
                samples.setdefault(k, {**x, "world": f"{r['set']}/{r['job']}/{r['world']}"})
        with open(os.path.join(a.out, "shapes.json"), "w") as f:
            json.dump({"shapes": dict(census.most_common()), "samples": samples}, f, indent=0)
    if a.json:
        print(json.dumps(summary, indent=1))
    else:
        if skipped:
            print(f"skipped (not capable): {', '.join(skipped)}")
        for s, st in summary["sets"].items():
            print(f"== {s}: {'PASS' if st['passed'] else 'FAIL'} worlds {st['worlds']} replay {st['replay']} "
                  f"invariant breaches {st['invariant_breaches']} errors {st['errors']} bad {st['bad_total']}")
            for c in st["crashed"]:
                print(f"   crashed {c}")
            for k, v in st["bad"].items():
                print(f"   {k}: {v}")
            for k, v in st["known"].items():
                print(f"   {k}: {v} (known: {KNOWN.get(k.split('/', 1)[1], '?')[:90]})")
            for k, (c, n) in st["mutations"].items():
                if k.startswith(PLANTS) or c < n:
                    print(f"   plant {k}: caught {c} of {n}{'' if k.startswith(PLANTS) else ' (sealed)'}")
            for k, (f, n) in st["controls"].items():
                print(f"   control {k}: flagged {f} of {n}")
    return 0 if rows and not skipped and all(st["passed"] for st in summary["sets"].values()) else 1


def git_head(checkout):
    try:
        return subprocess.run(["git", "-C", checkout, "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def run_parallel(runs, checkout, agents, days, jobs, out):
    """Each world in a fresh interpreter (the world scripts patch the engine's modules at load), `jobs` at a
    time; their temp dirs are removed as each ends."""
    root = tempfile.mkdtemp(prefix="c1-modern-")
    rows, live = [], []
    try:
        queue = list(enumerate(runs))
        while queue or live:
            while queue and len(live) < jobs:
                n, r = queue.pop(0)
                spec = {**r, "checkout": checkout, "agents": agents, "days": days,
                        "tmp": os.path.join(root, f"w{n}"), "result": os.path.join(root, f"w{n}.json")}
                log = open(os.path.join(root, f"w{n}.log"), "w")
                p = subprocess.Popen([sys.executable, "-I", "-B", os.path.abspath(__file__), "--worker",
                                      json.dumps(spec)], stdout=log, stderr=subprocess.STDOUT, cwd=checkout)
                live.append((p, spec, log))
            p, spec, log = live[0]
            p.wait()
            live.pop(0)
            log.close()
            try:
                with open(spec["result"]) as f:
                    row = json.load(f)
            except (OSError, ValueError):
                with open(log.name) as f:
                    row = {"set": spec["set"], "job": spec["job"],
                           "world": world_name(spec["seed"], spec["mind"], spec["arm"]),
                           "crashed": f"worker exit {p.returncode}", "traceback": f.read()[-4000:]}
            shutil.rmtree(spec["tmp"], ignore_errors=True)
            rows.append(row)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return rows


if __name__ == "__main__":
    sys.exit(main())
