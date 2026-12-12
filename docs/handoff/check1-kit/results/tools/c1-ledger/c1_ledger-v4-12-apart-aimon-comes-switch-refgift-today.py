"""Realness check 1, the record and the mind agree (plan/realness-checks.md; Steering 2026-12-07 23:48Z). $0, no model.

Every prompt the engine writes for a mind is read, as it is built, against the log up to that moment (the events
emitted before it, the log a replay rebuilds): each engine-written fact must have its cause in that log, and agree
with it on who, what, how much, which day and which state. Nothing is read from the engine's state: the checks
derive what they need from the events alone. Classes (the bar is 0 contradictions in each):

  note      "# Today" and "# Earlier" lines: the event the note records happened at the note's own day and time,
            between the people it names, with the amounts and place it names, before the prompt.
  core      "# Core memories" lines the engine dated (core-day, 70): a note-shaped line, read as a note at its day.
  claim     "# What I've been told" lines, the claims inside "X told me: ..." notes, and the claims a pass or a
            listener's turn states: the day it reached the holder, the one who told it (and that a `told` brought
            one "as X asked"), never "whom I've never met" about someone the holder has met, and the claim itself
            against its origin event (who did what to whom, the goods and due, the quote a cut of the words said).
  belief    "# What I believe": thief, food_missing, supplier, broke and late (first-hand and heard), each with its
            cause before the prompt and no later event that ends it.
  relnote   "# People I know" notes (stole from me, tried to rob me, broke their word to me, paid me late), in every
            prompt that shows them (a decide prompt's one line too).
  debt      an answer's or a decision's facts about what is owed: "Today you have given X n food and refused them m
            times", "you owe them nothing", "You owe X ...", "X owes you ...", "That promise stands", the "owed to
            you" and "you owe them" fields, against the contracts the log holds open, done, broken or made good.
  tell      tells and comes in an answer's tail and fields: "You have not yet told X ...", "You told X ...", "You never
            got to tell X ...", each message's state field, "X asks you to come to them. You will..."/"You will not
            go", and the "you go to them" field.
  now       the "# Now" clock: "Day N, HH:MM" is the tick the prompt was built on.

  own_act_missing  (v3f) an own act of the listener's of today or yesterday (the log's, below) that its answer prompt
            doesn't show: no line "day N HH:MM <words>" in "# Earlier", nor its note in "# Today", past what "And N
            more." counts. Read in any build, so a build before record-lines counts what it left out.
  own       (v3f, a build with record-lines) "# Earlier" leads with exactly those acts, newest first, up to the cap,
            then "And N more.": a line out of place `order`, one not shown `not_shown`, the count `more_count`, a
            block line again among Earlier's other lines `dup`.
  sayback   (v4-10, R4) every line a villager says back as a reading books its promise, from the log: its booking,
            who says it to whom, never stale, and its words the clause's place, time and goods (see v4-10 below).
  lately    (v4-10) "# Lately with NAME", read whole against the lines said aloud between the two (see v4-10).
  voids     (v4-10, breach-voids) a villager's breach names exactly the player's open half of the meeting it voids.
  paid      (v4-11, Part B) a give paid toward a debt counts what the debt still owed, and a kept or mended names
            exactly the gives that paid toward it (see v4-11 below).
  days      (v4-12, remembered days) in a world whose `memory` stake has `days`: each remembered line's day named as
            the clock line names it, and "# Earlier" in time order (see v4-12 below).
  aimon     (v4-12-aimon) a wanting turn's offered sides of the ledger, each held by the log; and the note of an
            intention ended once its side was clear (see v4-12-aimon below).
  refgift   (v4-12-apart-aimon-comes-switch-refgift, read in `note` and `claim`) a typed gift the engine refused: its receiver's note, and what
            every `said` claim of its line says came of it, at every hop (see v4-12-apart-aimon-comes-switch-refgift below).
  aimcomes  (v4-12-apart-aimon-comes) a wanting turn's offered promises to come, each open in the log, with the line for what
            it offers; and the note of an intention ended once its promise was over (see v4-12-apart-aimon-comes below).
  own_today (v4-12-apart-aimon-comes-switch-refgift-today) in a world whose `memory` stake has `today`: an answer's own acts of today, each in
            "# Today" at its time, once, and never in "# Earlier" (see v4-12-apart-aimon-comes-switch-refgift-today below).

Usage (an explicit checkout, from any directory):
    python3 -I check.py --checkout CO --out DIR [--seeds 1 2 3 4 5 6] [--minds stub hears fake] [--arms fly block]
                        [--days 4] [--cover]

The worlds are research/preplay-70/check.py's (imported from --pre70, its sha256 recorded): joon's play-70 flags,
a scripted player that asks for food, asks villagers to tell others to come, borrows and settles. --cover adds
coverage worlds (seeds x stub and fake, fly): minds write up to 2 core lines a night copied from the day's notes, as
32B wrote them (bare "HH:MM ..."), and the player pays every second loan late (after its due: a breach, then a
`settle` that makes it good), so core days and the broken and mended states reach prompts.

Out: DIR/worlds.jsonl (a line a world), DIR/summary.json (totals by class), DIR/samples.json (each contradiction
class's first examples with the prompt's lines around them).

v3 (standing pre-sign-off check, Steering 2026-12-08 00:57Z): --stake K=V (repeatable) starts every world with
persist.start(..., K=V) on top of the play-70 flags, so a PR's stake is on (meet=true, hearsay=true, between=true).
Shape census: every engine-written sentence the per-line parsers don't own (the "# Now" body sentence by sentence,
"# How you act" lines, SCHEMA "For kind=" lines, and every section head) is reduced to a shape (quotes, names,
numbers and name and goods lists taken out) and counted. --shapes-out writes the run's shapes; --shapes-known reads a
baseline's, and every shape outside it is reported as `unknown/<where>` (a count, and samples), not skipped. A new
shape is either given a rule here or shown to carry no fact the log could contradict. Lines in "# Today", "# Earlier",
"# Core memories", "# What I've been told", "# What I believe" and "# People I know" already report a shape no
parser reads as `<class>/unparsed`.

quote-apart (the check-1 thread, 2026-12-11; lesson L64; the ledger thread's sale-apart fix, fafa417): this file
with base sha256 f41a71e7, folded by results/raw/realness/c1-ledger/standing/v4/build/quote_apart.py. A quote
(a sell_to ask) may end in a third way where the checkout's verbs.QUOTE_END has it: a sell_to receipt "not together",
when the buyer's yes was filed "not together" (the two had parted, so nothing was said). Class `quote`: such an end
is taken only where QUOTE_END names it, and a quote ends "not together" exactly when its end cites the buyer's agree
receipt filed apart (not ok, "not together", by the ask's buyer to its seller, after the ask) (`quote/apart`; before
the fix such a yes settled as a failed sale, a `deal` citing a yes that went nowhere, and reads here as quote/apart).
Plants: each no-sale end the log reads right, its why turned: "not together" to "declined" (quote/apart_lost), any
other to "not together" (quote/apart_made).

v4-12-apart-aimon-comes-switch (the check-1 thread, 2026-12-12; body-switch, Steering 00:58Z and 01:00Z, plan/three-cores-steering.md):
v4-12-apart-aimon-comes (sha256 d991e058) with a promise put to a villager again after a possess dropped its decision
read as Phase 4 step 1 has it (Contracts._own_word_back, Review of #251 F1): a player who takes a body back takes back
its own word, the decision the body made about it while let go falls away, and let go again the body is asked afresh,
a new `deciding`. Every version since v4-8-wants-c kept the first `resolved` and read the turn on the fresh ask as
decided (life/promise_decided): no standing player let a body go before check-sandbox-v4-7f.py (standing/v4/build/
make_script47f.py). Now a `deciding` clears its clause's decision, and one put while a decision stands with no possess
of its body since is bad (life/promise_reasked). (standing/v4/build/switch_fold.py)

v4-12-apart-aimon-comes (the mind thread, 2026-12-12; aim_comes, Steering 2026-12-12 00:04Z point 3b, plan/three-cores-steering.md;
lesson L64): v4-12-apart-aimon (sha256 4067513c) with the reads of a world whose living stake has aim_on's row and
aim_comes' (patches/mind-aimcomes/make_aimcomes_tool.py). (1) A wanting turn's offered sides may also be "my promise to
come to NAME" or "NAME's promise to come to me": only in a world with the row, each a promise the log holds open that
way before the prompt (`life/aimcomes_*`); and the turn's aim_on line is the one for what it offers, aim_on's own where
only goods are offered, the promises' where only promises to come are, the joint one where both are (`life/aimon_line`).
(2) A note "my promise to come to NAME is over; I no longer mean to: <words>" or "NAME's promise to come to me is over;
...", read as aim_on's notes are: the villager's `life` aim_end at its day and time, why "settled", about NAME, on that
side (come_mine, come_theirs), ending an intention set in those words (`note`). What the end cites (the `kept` or
`breach` that ended the last such promise, or for a meeting's other half the breach it fell away with) is the engine's
invariant's (invariants.wants_violations), which every set runs. Plants: an offered promise turned the other way, or
naming someone the log holds no promise to come with; aim_on's goods line in place of the one shown; a note's side
turned, or its words changed. aim_on's own line plant takes away whichever line is shown, and its who plant now
names, as it says, someone the log holds nothing with (it named anyone not offered, and a debt to one the turn may
not name read as held: 2 of 294 missed in the aimon set's worlds at 98db237).

v4-12-apart-aimon-comes-switch-refgift-today (the mind thread, 2026-12-12; 3a, each own act once under its own day, Steering 2026-12-12 00:04Z point
3a, plan/three-cores-steering.md; lesson L64): v4-12-apart-aimon-comes-switch-refgift (sha256 0555c461) with the reads of a world whose `memory`
stake has the row `today` (patches/mind-today/make_today_tool.py). There an answer's own acts (record-lines (a), the
log's, as `own` derives them) are placed by their day. (1) Each act of today is in "# Today" at its time and in no
line of "# Earlier": a no, which writes the one who says it no note, in its own line "HH:MM <words>"; any other act as
its note, or in its own line where Today doesn't show its tick's notes (its clip cut them, or the bedtime fold filed
them before midnight's turn): the line "HH:MM <words>" once; and for an act whose note says it in other words (a
meeting at a place, a wait alone, a part payment, a payment with more given) that line, or else a line of Today at
that time that is no other act's own line (its note). Today's lines are in time order (`own_today`: `missing`, `dup`,
`in_earlier`, `order`). (2) "# Earlier"
leads with the acts of yesterday that Today doesn't show (a note of yesterday's still in Today before the fold),
newest first, up to the cap, then "And N more." (`own`, as before); every act is shown, or counted
(`own_act_missing`). Today's own lines are read here, not as notes. Plants (on an act read in its own words): an own
line of today moved an hour, its name swapped, dropped, shown twice, put back at the head of Earlier, or put out of
time order. In a world without the row, the reads are v4-12-apart-aimon-comes-switch-refgift's.

v4-12-apart-aimon-comes-switch-refgift (the ledger thread, 2026-12-12; refused-gift memory, Steering 00:23Z, plan/three-cores-steering.md; lesson
L64): v4-12-apart-aimon-comes-switch (sha256 85d2f97a) with the reads of a checkout whose refused typed gift leaves its
receiver what came of it (claims.refused_x; research/ledger-core/failed-give/make_refgift_tool.py, the rules in
check1-rule-spec.md beside it). A refusal is a give receipt, not ok, citing the `hands` reading of the player's line,
which read a "gives now" that pays nothing back of the receipt's good (Log._refused). (1) A `said` claim, wherever
one is read (a "# What I've been told" line, a "Y told me: ..." or "heard people say: ..." note, a pass's or a
listener's turn), ends after its quote in what its line came to exactly when the log refused the line's gift before
the words were written (a note: the pass that wrote it; anything else: the prompt), in the words of the refusal's why
and the reading's good and count: ", but had no G to hand over, so nothing changed hands" (a count of all), ", but
didn't have the N G to hand over, so nothing changed hands" (a count of N), ", but nothing changed hands" (the
receiver had left or fallen asleep); every other claim ends at its quote (`claim`, why `outcome`). (2) The receiver's
note "A offered me <N G|all their G><how>. Nothing changed hands.", how " but had none to hand over" (a count of all),
" but didn't have it to hand over", ", but I had left before it was handed over" or ", but I had fallen asleep before
it was handed over", read at its own day and time: that refusal there, from A to the holder, with the note's good,
count and why (`note`). A checkout without claims.refused_x is read as before: no outcome is due, and such a note has
no cause. Plants (refused/...): a note's why, count or good turned; a note added at a line whose gift was not
refused; a claim's outcome dropped, turned, its count changed, or added to a claim with none (in "# What I've been
told" and in a "told me" or "heard people say" note).

v4-12-apart-aimon (the mind thread, 2026-12-11; aim_on, Steering 17:33Z, plan/three-cores-steering.md; lesson L64): v4-12-apart
(sha256 2a70a050) with the reads of a world whose living stake has the row `aim_on` (research/mind/
make_aimon_tool.py). (1) A wanting turn's reply shape may carry "aim_on":"<side>|...|none", each side "what I owe
NAME" or "what NAME owes me": with its line, only in a world with the row, and each a side the log holds between the
villager and NAME before the prompt (an open clause of goods that way, or a word of goods broken that way and not
made good) (`life/aimon_*`). (2) A note "I owe NAME nothing now; I no longer mean to: <words>" or "NAME owes me
nothing now; ...", read at its own day and time: the villager's `life` aim_end there, why "settled", about NAME, on
that side, ending an intention set in those words (`note`). Plants: a side offered turned the other way, or naming
someone the ledger holds nothing with; the line dropped; a note's side turned, or its words changed.

v4-12 (the mind thread for the check-1 thread, 2026-12-11 17:17Z; remembered days, Steering 15:31Z,
plan/three-cores-steering.md; lesson L64): v4-11 (sha256 298792f2) with the reads of a world whose `memory` stake
has `days` (research/mind/make_days_tool.py). There each remembered line's lead names its day as the prompt's own clock
line does: "today", "yesterday", and the clock's "Day N" only before yesterday ("- yesterday 19:10 went to find X";
"# Lately with X": "- yesterday 19:10 I: ..."; "# What I've been told": "- Yesterday: ..."; a core line's outcome:
"yesterday at 19:10"), never the stake-less "day N HH:MM" (`days/label`, `days/old_lead`); and "# Earlier" is oldest
first, an answer's own acts among its other lines, "And N more." last (`days/order`). The sections are then put back
as the engine without the stake writes them (each lead's day counted from the clock's Day, "# Today"'s lines of today
with their bare time, an answer's own acts back at the head of "# Earlier", newest first), and every read before this
one reads them as it did ("# Lately with" whole, as v4-10 reads it). In a world without the stake no lead says
"today" or "yesterday" (`days/stray`). Plants, each read on the whole prompt: a lead's day word (today for yesterday,
or back; Lately's lines too), a lead the stake-less way, two of Earlier's lines out of order, a core outcome's day
word, a told line's day word. Its small standing set (Steering 16:32Z: each keyed-off core change brings one): `days`,
v4-7c's worlds under triggers "wants" and the `memory` stake's `days` (--stake memory_days=1), only where the checkout
has the stake (live.py's --memory-days).

v4-11 (the check-1 thread, 2026-12-11; Part B, a give toward a debt pays it: Steering 15:35Z, plan/three-cores-steering.md
"plan-step gives"; the ledger thread's spec research/ledger-core/part-b/check1-rule-spec.md; lesson L64): v4-10 (sha256
a1c6490a) with a villager's own give of a good it owes the receiver read as paid toward that debt. The log keeps each
`receipt` with why "paid" by the clause it names (`toward`) and how much counted (`pays`): an open clause owes its
terms less those pays (each `kept` or `breach` sets it back to its terms), and a broken one what its breach owed less
every pay toward it, before or since (Log.left, Log.still_owed). So every line that says what is owed now says what is
left: "# My promises" ("I owe X S", and a broken word with pays "..., and I still owe them S of it."), the answer
tails and OWED fields, a living turn's ledger lines ("X promised you T and still owes you S of it.") and its `owed`
tension, core outcomes ("I still owe X S"). Notes (both sides): a part paid ("paid X n g toward the T I owe them; I
still owe them S"), the last of it by a give ("paid X the last of the T I owed", "... I had promised, late"), the rest
handed after a part ("handed X the rest of the T I owed", "... I had promised, late"), past the debt ("gave X n g
more"), a breach after a part ("didn't hand X the S I still owed of the T I promised <due>", "X promised me T <due>
and didn't hand over the S still owed"); the plain kept, mended and breach notes now need no pays toward the clause.
Own acts as own_acts.py words them (a paid give; no line for a kept or mended a give paid in full). The gift in a paid
receipt is only what is past the debt: its "gave" claim, its gift occasion and its warmth's detail. Class `paid`: a
receipt's `pays` is min(its count, what the clause still owed of that good), toward a clause open or broken and not
made good; a `kept`'s or `mended`'s `payments` are exactly the receipts toward its clause before it. A turn's ledger
lines, an answer's plain tail (feel/gate) and `remind`/`settle` on a turn's menu read the partly-paid forms too. Where
the player's body is in a tension turn is read from the world's state (listed, at the place, or in reach: Living._here),
as mind-wants reads a want turn's; v4-10 let any "is here with you" stand for the held body. Plants:
a note's still-owed amount and its "the last of" / "the rest of". The `paid` player check-sandbox-v4-7d.py (fake living
turns hand creditors what they owe; brings of three loaves or a coin) reads them in numbers.
And mind-wants (#248, engine 120, merged 2026-12-11 ~16:23Z) with Phase 4 step 1's `cause` rules (#251, open at
16:47Z): the mind thread's research/mind/make_tool.py on #251's head abff89d (sha256 da9480c9), applied last, reading
this version's Part B stage as it reads v4-9 (so without its v4-8-wants-b patch, which v4-9 reads at the breach
itself): the v4-9-wants-c and v4-7-wants sections below. Small standing sets of their own (Steering 16:32Z): `paid`
(the paying player), `wants` (triggers "wants") and `cause` (triggers "wants" and the contracts key `cause`, where the
checkout has it).

v4-10 (the check-1 thread, 2026-12-11; R4, say it back: Steering 14:49Z and 15:15Z, plan/three-cores-steering.md;
the ledger thread asked for a rule that reads the line's place, time and goods against the clause it cites, lesson
L64): v4-9 (sha256 2797b320) with two classes and two note shapes. (1) `sayback`: every line a villager says back as a
reading books its promise (`voiced`, turn `sayback`) is read from the log at the world's end: it is the event right
after the contract it cites, in the same tick, a booking of a reading of the villager's reply (`vow` or `bring`); said
by the one who owes the first clause to the one it is owed, a body a player held then; neither of the two said a line
between the reply and the booking; a time of day the clause holds has its hour in that time's window; and its words
are the clause's in this file's own words (sayback_words): "Then I'll meet you <place> | come and find you | bring you
<goods>[ <place>]" and when: the part of the day today or tomorrow ("at dusk today", "tomorrow morning", "tonight"),
"<time> on Day N" further off, "right away" for a place with no time of day, else "by <slot> today | tomorrow | the
day after tomorrow" (by <slot> on Day N further off). Bookings with no line said back are counted by what the log shows
(a line between them; no held body; else apart or asleep, which the log alone doesn't show). (2) `lately`: "# Lately
with NAME" (memory and repeats, engine 116 on; no version before read it) is read whole: exactly the newest lines said
aloud between the two from before today that the engine keeps (6 from before the day of each line and 6 of that day,
Sim._said_to) and fits (600 characters with its head, Sim._lately), oldest first, each "- day N HH:MM I|NAME:
"<words>"" as said (a player's line clipped to the checkout's SAY_MAX, a reply's or a line said back to 200, a living
line as logged); an answer to someone it has such lines with carries the section (`lately/missing`), about them. (3)
Notes: 'I told X: "..."' and 'X said to me: "..."' quote a line said back too. Self-test: the line's place, day, part
of the day and goods (`sayback/*`, on the events and on the notes), and the Lately section's lines dropped, swapped
in order, their speaker, time or words changed, and the section dropped from an answer (`lately/*`).

v4-9 (the check-1 thread, 2026-12-11; Steering 14:17Z, plan/three-cores-steering.md: a higher come-ask `all` player,
check-sandbox-v4-7c.py, to read at least 200 booked comes): v4-8 (sha256 f83c6c7e) with the player's half of a meeting
falling away as the engine lets it. That player's promises for tomorrow stay open a day, so more villagers break a
meeting that has the player's half (`mine`). Where the villager never came (its `breach`) and the body didn't stand at
the place within the hour, the engine sets the half `void` and writes no event (Contracts._mine_after, "broke"); where
the body stood there, the half is kept alone (a `kept` right after the breach). v4-8's log left the half open, so a
living turn's ledger lacked a line the engine rightly dropped ("Ribalu Orlen promised to come and find you in the woods
at dusk on Day 5."). v4-9's log sets the first open half `void` at the villager's breach; a `kept` of it that follows
makes it done.
And the first-hand late belief is worded by the latest mend, as Contracts._mend words it ("came round late" where
the mended clause is a come, else "paid me late"); v4-8 wanted "came round late" where any mend of the pair's was.

v4-8 (the check-1 thread, 2026-12-11; the vow gate, #246, engine 119 provisional, reads a villager's promise to come
only where the player's line asks for one, so the `all` player asks: check-sandbox-v4-7b.py): v4-7 (sha256 692e27cd)
with the player's half of a meeting moved as the engine moves it. The player's "Meet me in the woods at dusk." names
the place, so under plans_mine (engine 86) the meeting is the player's word too, a second clause (`mine`). A sick or
held villager's clause that misses moves a day on (`missed`), and the engine moves the player's half with it
(Contracts: `mine` takes clause 0's at and due while both are open; plans-2a, Review of #191 F2). v4-7's log moved only
the clause a `missed` names, so a living turn's ledger said the half's old day and a kept half's claim ("promised to
come to me in the woods at dusk on Day N and came") found no origin. v4-8's log moves the open half too.

v4-9-wants-c (the mind thread, 2026-12-11 15:25Z; Phase 4 step 1, joon 13:49Z, plan/three-cores-steering.md; lesson
L64): v4-9 with v4-7-wants' lines, and the lines of the contracts key `cause` (promises kept or broken from a cause). A wanting
villager's turn about a promise of its own, "Why it is your turn: you promised <the clause in the ledger's words at the
prompt's tick>, and whether you keep your word is up to you.", against the `trigger` the log filed for it at that tick
(kind promise, key promise:<contract>:<clause>, citing the `deciding` the rule logged for that clause, and nothing
else): the clause open, owed by the villager to whom the trigger names (never the player's half of a meeting), asked
before the prompt and not yet decided, the prompt's tick before the ask's `until`, in a world with the key, and not
within `press` ticks of the same want's last wake (`life/promise_...`). The reply shape asks "keep", with its line, in
that turn and in no other prompt (`life/keep_...`). Plants: the promise's day and whom; the shape dropped, or stray.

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

v4-7 (the check-1 thread, 2026-12-11; Steering 08:08Z and 09:23Z, plan/neon-audit-steering.md: the two-way clock-hour
rules come in as a candidate before the genie's two-way PR merges, lesson L64): v4-6 (sha256 d01a34cc) with two-way's
reads (#244, talk key `twoway`; the player's own promise, read by #242's interpret, is booked as a clause the body
owes). (1) A two-way clause's place and window are said as sim_twoway.tw_x says them, wherever the checker words a
clause's time (`tw_said`, in `cdue`): a clock hour ("at 15:00 tomorrow"), a day's waking hours ("on Day 3"), G2's
window by its slot, at a map place or a home ("at Rine's home", the home of the one it is promised to first). A late
claim says the promise's own place and hour, as kept and broke do. (2) Notes: a home as the place, a clock hour,
"come and see", the verb read against the clause (Contracts._plan_verb), and the two-way contract (`twoway`) beside
G2's vow and plans-2b's bring. (3) The answer tail's two-way sentences, each backed by the log and none left out: "X
promised to meet you ..." for each come the speaker owes the listener on its own word (`tw/come`), and "What X just
promised you holds nothing: <why>." for each `unheld` within the hour (`tw/unheld`). (4) The interpret prompt
(`interp/...`): its clock, the line it reads (the log's words), the earlier lines between the two and "What stands
between them now:", each against the log (a clause's hour where a miss has moved it a day on); an open ask is one no settling event has cited yet (a reading that cites it,
`mind_yesno`, settles nothing). (5) An old rule made exact: "You told X what Y asked you to pass on" and "You never
got to tell X ..." are never said while a tell to X for Y is still open (relay-1 R12, Claims._tell_ends; under v4-6 a
past end of that state passed, and 4 of 14 tell/state plants at #244's head went uncaught). (6) Plants: a two-way clause's hour, day and home, its verb, an unheld why,
a come or an unheld left out, and the interpret prompt's clock, line, earlier lines and standing lines.

v4-6 (the check-1 thread, 2026-12-11; Steering 08:08Z, plan/neon-audit-steering.md "Steering 08:08Z": v4-6 carries
#237's core-outcome rules, the two-way clock-hour rules and interpret's standing lines, each as it arrives; this is the
first, which arrives with #237): v4-5 (sha256 7005c1f3) with the living thread's core-outcome reads applied as written
(research/living/core-outcome/make_tool.py, sha256 35410bab; its note "v4-4-core" below), and one change: a dawn's
"# How I feel" is read block by block (`feel/dawn_about`) only where the checkout's living dawn speaks of the people its
latest causes name (#237's sim_living.DAWN_ABOUT); a checkout without it is read as v4-5 reads it. The core-outcome
reads need no such gate: a checkout without #237 writes no "(What came of it: ...)" and no `sleep` refs, so its core
lines are read as v4-5 reads them, and the planted outcome a line never had (core/outcome_added) is caught there too.

v4-5 (the check-1 thread, 2026-12-11; Steering 06:45Z, plan/neon-audit-steering.md "Steering 06:45Z": "v4-5 should
read the four kinds v4-4 currently only counts", in the target world, --sandbox plus --living): v4-4 (sha256 b11ceffd)
with these changes. (1) An intent's end as a deliberation's occasion ("you did what you set out to do: G", "you had to
give up on what you set out to do: G", a failed shop step adding its reason) is read against the log: an intent_done
or intent_failed of the holder's inside the occasion's hours (OCCASION_TICKS before the prompt), whose intent_set gave
the goal G word for word (read from the section, since a goal is the mind's own words), and the reason its why gives
(`occasion/intent_end`). (2) Hunger as an occasion is read against the same "# Now" section (no food carried; coin
at or over the food price exactly when it says enough coin, and the too-little-coin line exactly when not;
`occasion/hunger`), and against the engine's state at the prompt's tick: the section's hunger, food, coin and price
are the villager's, and hunger is at or over its trigger (`occasion/hunger_state`). (3) "X, whom you <relation>, is
here": X is in the section's "Here:" list unless that list is cut (`occasion/person_not_here`), and the relation is
Sim._notice's band of the holder's affinity for X at the prompt's tick (`occasion/person_rel`). (4) Warmth in "About
X" with no "# People I know" line for X is read against the holder's affinity for X at the prompt's tick (`feel/warmth`;
counted `feel/warmth_state`); a gift cause citing a keyed offer that gave goods is read against the deal's goods
(`feel/cause_detail`; counted `feel/detail_offer`). Hunger, inventories and affinity are state the log doesn't carry:
these are the only reads that use the engine's state (Checker.live, the world's own Sim, set where the world starts),
and each reads the prompt at the tick it was built. The self-test plants occasion/who, occasion/person_rel,
occasion/hunger_coin, occasion/hunger_food, occasion/intent_goal, occasion/intent_end, feel/warmth and
feel/gift_detail. (5) v4-4-plain's rule (the genie thread's research/clunk-core/make_tool.py, sha256 c8fd78fe, for PR
#241): where the checkout gives every listener living-3's plain-talk gate (engine 111's sim_typed.NOTHING_CHANGES), an
answer's "Nothing changes hands in this talk." is read as a feeling holder's is in any world with `hands`, and the
converse is asked of every listener; a checkout without it is read as v4-4 reads it. The standing sets: as v4-4's, plus `target` (research/economy1/play/check-sandbox-v4-4-target.py,
--sandbox as it ships with --stake living='{"who": 0, "triggers": "both"}'; standing/v4/run-v44-standing4.sh).

v4-4-core (living thread, 2026-12-11; Steering 04:52Z, plan/living-main-steering.md "Turns off the critical path,
Ritaro's stale wait, and the refused gift", PR A: "a check 1 tool version that reads the outcome clause against the
ledger, with planted wrong outcomes caught"): the base tool (see make_tool.py's sha in the run's README) with two
reads. (1) A "# Core memories" line may end "(What came of it: ...)" (engine core-outcome): the line before it is read
as before, and the clause is read against the log. Which promises a line speaks of is the `sleep` event's `refs`
(one list a promoted line; a night without links promotes lines that speak of none); the lines a prompt shows are
the newest of the holder's core memories. Each clause's words are re-derived from the log up to the prompt: kept
(paid or handed, came, waited, with its day and time), broke and not made good, broke then made good, still owed with
its due (each `missed` moves it; "when we next meet" once none is left), or no longer standing (open, its other side
broken). `core/outcome` a clause that disagrees, `core/outcome_missing` a linked line without one, `core/outcome_stray`
one on a line that speaks of none, `core/outcome_lines` more lines than the log's refs. The self-test plants
`core/outcome_*` (a name, a number, a time, a state, an outcome dropped, one added). (2) A dawn's "# How I feel"
speaks of up to 3 people, those the holder's latest mood-moving moves name, the latest first (ties by id), each block
read as a turn's is (`feel/dawn_about` where the people or their order differ); the self-test plants a block
dropped.

v4-4 (the check-1 thread, 2026-12-11; Steering 03:22Z and 03:31Z, plan/living-main-steering.md: "The belief/victim
gap gets fixed as v4-4 after #227 merges, with that plant added as a test", and the `all` set's fake worlds plan):
v4-3 (sha256 e64a3cd4) with three changes. (1) A heard "broke their word" belief is read against the claims that
could have set it (Checker.heard_setters), not any claim of its teller's behind it. Contracts._heard_word sets it by a
claim of a breach taken up while none stands, never by one of a breach whose repair the holder still holds; the
breaker's own breach to the holder sets it first hand, and its own repair takes it away unless another of its
breaches to the holder stands (Contracts._mend); a repair heard of may lift it to "paid late". Whom the word was
broken to and who told it are the setting claim's (`belief/setter` where no claim that could have set it came from
the line's teller). What the holder still holds when a claim arrives (one may have been pushed out by the keep) isn't
in the log, so where the outcome rests on it both ways are followed. A "paid late" belief is still read against any
repair claim behind it. (2) The self-test plants `belief/victim_other`: the reading of a claim behind the line that
could not have set it (v4-3 passed those; one passed in its self-test at cfdf84a). (3) Coverage counts
`promise/planned`, `note/planned` and `core/planned`: lines of a promise with a place or a time of day (v3g's plans).
The standing sets: research/economy1/play/check-sandbox-v4-4.py (every off key on, its fake minds planning as
c1_plans.py's do; run with --stake living='{"who": 0, "triggers": "both"}'), check-sandbox-v4-3-literal.py and
check-sandbox-v4-3-buy.py.

v4-3 (the check-1 thread, 2026-12-11; Steering 02:46Z, plan/living-main-steering.md "Check 1 v4-2": "build v4-3 now:
v3s's quote rules (02065423) on top of v4-2 ... #227 then runs v4-3 at 0 on its own head"): v4-2 (sha256 0e52b112)
with the two-step buy's quote rules of c1_ledger-v3s.py (sha256 02065423, #227's tool): the seller's quote 'I told X:
"I can sell you 1 food for N coin. ..."' read against the sell_to ask filed with it and the food price in force at X's
line (note/quote), and class `quote` (every sell_to ask ends once, within its wait, as its terms say; a typed sale
cites a quote). Built by `git merge-file` of v4-2 with v3s's changes over v3r (sha256 440de81e, the version v3s was
built on): no code conflicted, only these notes, and v3s's own follow v3r's. A world without `buy` holds no quote and
is read as v4-2 read it. The standing sets: research/economy1/play/check-sandbox-v4-3.py (every key the preset leaves
off turned on; run with --stake living='{"who": 0, "triggers": "both"}') and check-sandbox-v4-3-literal.py (--sandbox
as it ships, the same player); both read the preset's `typed_buy` (in --sandbox from #227 on).

v4's own rules (v4-2 on): "traded with X: gave G, got W" is read against the deal's own sides (what the holder gave
and got, as the deal moved them; before v4 any offer deal between the two passed it, whatever its goods), and in a
split world a chosen act's refusal ("X would not sell me axes for less", "X offered me food for hoes; I said no", a
kin's) is about the good its run named (the chooser's latest `trade_due` to X), not any good X makes. Found by v4's
self-test on engine 104 with every key on: 100 of 561 hoe/axe swaps passed through those two shapes.

v4 (the check-1 thread, 2026-12-11; Steering 2026-12-10 17:41Z, plan/living-main-steering.md "B. Check 1 tools": "the
check 1 thread builds v4 as their union and registers its sha ... v4 becomes the standing tool"): the union of the
three tools that signed off their keys' PRs at once, each the last its thread named for v4:
  living  c1_ledger-v3p-living-4.py (sha256 97e14286): living-1's turn and dawn prompts (ledger lines, "Why it is your
          turn", "# What I am waiting for", remind beside a stated debt) and living-2's reads (each tension's reason
          against the ledger, settle on the menu only beside a stated debt, the line a turn answers) and living-3's
          class `feel` ("# How I feel" against the log's feel moves, and the gated plain-talk tail).
  buy     c1_ledger-v3r.py (sha256 440de81e): v3q's refused talk sale, and the netted sale's notes and whole-price
          claims of buy x hands.
  split   c1_ledger-v3o-split-2.py (sha256 7c68bbaa): hoe and axe, a need named by its good, supply buys read
          against the receipt's own good, the supplier belief keyed by the good, a named buy's failed note.
Built by `git merge-file`: the living tool with the buy tool's changes over c1_ledger-v3p-living.py (sha256 5cc92db5,
the version v3q was built on), then with the split tool's changes over v3o (sha256 f6fd6641). No code conflicted; only
these notes did, and each tool's own notes follow in that order. In code comments "v3p" names the living lineage and
"split" step 3b's. A world without a key is read as that key's own tool reads it. The standing sets: research/economy1/
play/check-sandbox-v4.py (`asiimov.live --sandbox` with every key the preset leaves off turned on; run with
--stake living='{"who": 0, "triggers": "both"}') and check-sandbox-typed-2.py (--sandbox as it ships).

v3p (living-1, a villager's own turns; the living thread 2026-12-10, Steering 16:30Z plan/living-main-steering.md
condition 4: "Check 1 at 0 with `living` on, under a new tool version that reads the turn and dawn prompts"): in a
world whose genesis holds the `living` stake, the prompts of the two life calls (asiimov/sim_living.life_prompt, kinds
`turn` and `dawn`) are captured as the others are and read whole against the log.
  debt   each line a turn writes between "Right now:" and "Why it is your turn:" is the ledger between the holder and
         one person, and is read sentence by sentence against what the log holds for that pair before the prompt, in
         this file's own words: "X owes you <goods> <due>." and "You owe X <goods> <due>." (every open hand clause,
         each way), "X promised to come and find you <when>." and "You promised to come and find X <when>." (every
         open come clause), "X promised you <goods> and has not handed it over.", "X promised to come and find you,
         and did not." and their "You promised X ..." twins (the last two breaches each way with no `mended`), and
         "Open promises between you and X: none." only where the log holds none of these. A sentence the log doesn't
         back is `debt/ledger_extra`, one it backs and the line lacks `debt/ledger_missing`. The person the turn is
         about must have its line (`debt/ledger_no_line`), and so must anyone listed awake under "Here with you" who
         owes the holder goods or an unmended word (`debt/ledger_debtor_unlisted`), in a world with promises; a world
         without promises has no such line (`debt/ledger_no_promises`).
  life   "Why it is your turn": 'X said to you: "..."' is X's latest `spoke` to the holder before the prompt, those
         words, inside the two hours an occasion lasts, at a depth that still takes an answer; "you set out to find X,
         and you are with them now" a `seek` receipt of the holder's own turn toward X (and "(you meant to: ...)" the
         words of the moment that turn was for); "it is noon|it is dusk|you are hungry|your work is done|X is here
         with you, a moment you were waiting for" the `trigger` event of that tick, which must take a moment the log
         has the holder waiting for (set by a `life` event, not yet taken, lapsed or replaced), with its words, and
         noon and dusk not before their hour; "time has passed, and it is your turn" the stake's clock and this
         body's beat. A turn of its own (anything but an answer to a line) is a villager's the stake names whose body
         no player holds; a dawn call is such a villager's in a world that sets its own moments, at a tick the log has
         it wake. `remind` is on the menu only beside a line that states a debt to the holder (`life/remind_no_debt`),
         and is there when someone listed awake owes it (`life/remind_missing`).
         "# What I am waiting for" is read whole: its lines are exactly the moments the log has the holder waiting
         for (each `life` wait or waits set, less those a `trigger` took, a `life` lapsed dropped or a newer one for
         the same moment replaced, plus one a silent turn's receipt kept; at most the stake's `waits`), in order, in
         this file's own words (`life/waits`); a turn or dawn prompt of a villager with such moments carries the
         section (`life/waits_missing`).
  note   'X said to me: "..."' and 'I said to X: "..."' are also read against a `spoke` event (the speaker's, to the
         listener, those words). A `spoke` is face-to-face contact, as a `said` is.
  tell   "X asks you to come to them. You will not go": a coming that was kept (`came`) ends the yes it kept, as the
         engine has it, so the no is read against the requests told after the holder's last sleep and its last kept
         coming to X: one must have reached it, and no `come` may follow the first of them. v3o read every `come`
         since the last sleep as standing, and so called a no after a kept coming a contradiction; living's busier
         days were the first to reach one (the clock arm, 2 worlds).
The self-test (--mutate) adds life/quote, life/who, life/moment, life/waits, debt/ledger_number and debt/ledger_none.

v3p-living-4 (living-3: engine-kept feelings and the plain-talk tail; Steering 2026-12-10 17:58Z, plan/living-2-design.md
and living-3's merge bar: "a check-1 tool that reads '# How I feel' word by word against re-derived state and each cause
against its event, with self-test"). In a world whose `living` stake holds `feel`:
  feel   A turn, dawn or answer prompt of a villager the stake names carries "# How I feel" (`feel/missing`), and no
         other prompt or holder does (`feel/stray`). Its lines are read against the holder's `life` events that carry
         `feel` (moves of trust, familiarity and mood, each citing the event behind it), summed over the log before
         the prompt; what the engine's Checker (invariants.feel_violations) re-derives from the ledger events, this
         file reads in the prompt:
         "About X: <warmth> <trust> <known>": X is the one the call is about (an answer's: who said, offered or asked; a
         turn's: the first name its "Why it is your turn" line names; a turn whose why names nobody has no "About",
         `feel/about_who`). <warmth> is main's affinity in sim_choose's words, read against the same prompt's
         "# People I know" line for X where it has one (else counted `feel/warmth_unread`). <trust>: no reason yet
         where the log moved none, else by its sum (<= -300 "don't trust", < 0 "not sure", < 300 "a little", else
         "trust"); <known>: the sum of familiarity moves, as "hardly", "on one day", "on N days" (`feel/about`).
         "Why: ..." is exactly the holder's latest two mood-moving moves about X (one per cited event), oldest first:
         each in the occasion's own words for its why, with X's name, its time from the move's tick ("today at
         HH:MM", "yesterday", "on Day N"), and its detail read against the cited event where the log carries it (a
         gift of food or coin by its count, a debt paid or broken by the clause's goods; else `feel/detail_unread`)
         (`feel/causes`). The last line is the mood, the sum of mood moves, in five words-bands (<= -300 low,
         < -100 a little low, <= 100 steady, < 300 good, else very good) (`feel/mood`).
  gate   An answer whose tail holds "Nothing changes hands in this talk." answers a line said to it (the one it
         quotes) that its holder's `hands` reading read as `tells` or `other` before the prompt, and between "You
         answer them now." and that sentence stands only the ledger between the two, in _ledger_said's sentence forms
         (`feel/gate_unread`, `feel/gate_extra`); an answer of a feeling holder in a world with `hands` to such a
         line holds that tail (`feel/gate_missing`).
The self-test adds feel/trust, feel/known, feel/mood, feel/when, feel/cause_who, feel/cause_drop and feel/gate.
Run with --pre70 research/economy1/play/check-sandbox-living-3.py --stake living='{"who": 0, "triggers": "both"}'.

v3p-living-3 (living-2: a villager's own settle and the ledger's tension wake-ups; Steering 2026-12-10 17:58Z,
plan/living-2-design.md). In a world whose `living` stake has living-2's rows:
  life   'X said to you: "..."' is read against X's latest line to the holder that still takes an answer (one under
         the stake's `max_depth`): a line at the last depth is heard and sets no turn, so a later one with the same
         words is not the line quoted (a stub that settles says the same sentence at any depth).
         "Why it is your turn" of a turn the ledger woke the holder for (a `trigger` of that tick with when
         "tension"): "X promised you <goods> and has not handed it over" or "X promised to come and find you, and did
         not" is X's latest breach toward the holder with no `mended`, or with none an open hand clause of X's to the
         holder past its due time, in those goods, and is the event the trigger cites; "you owe X <goods> <due>, and
         you do not have it" is an open hand clause of the holder's to X due within the stake's `soon`, in those
         words, and the prompt's own "You carry" line holds less. ", and X is here with you" where X is listed awake
         under "Here with you" (or is a body a player holds), ". X is not here; you could go and find them" where X is
         not listed. The stake's triggers must be "both", and the same tension must not have woken the holder within
         `press` ticks (`life/tension_*`). Self-set moments are read under "both" as under "self".
         `settle` is on the menu only beside a line that states something the holder owes ("You owe X ...", "You
         promised X <goods> and have not handed it over."; `life/settle_no_debt`), and only in a world whose stake
         sets `settle`.
The self-test adds life/tension_number.
A world without the stake is read as v3o read it. Run with --pre70 research/economy1/play/check-sandbox-living.py
--stake living='{"who": 0, "triggers": "self"}' (or "clock", or who N).

v3q (buy-words, talk key `buy`: a typed line read as a buy is a sale; the buy-bug thread 2026-12-10; Steering 16:35Z
plan/buy-words-steering.md "check 1 at 0 with `buy` on"): v3p on a buy world reported 41 `claim` and `note/claim`
lines over 60 worlds, every one the sentence "X offered me 3 coin for 1 food, and I said no" (and its passed-on
forms). It is the claim Talk._settle_talk files for a no to a line said with a move, on the answer itself (the
`mind_answer` event); no version before read an answer as a claim's origin unless its move was an offer, and no
scripted player before this one put a talk sale to a villager, so the shape was new, not wrong.
  claim  an answer (`mind_answer`) whose deal is a talk move (asks_food, wants_to_buy_food), whose reply answers no
         and whose no is one the engine counts (not withheld for food, coin, undecided, apart or price) gives what the
         engine's own no gives: the asker (whom the reply is `with`) "asked <the listener> for food / offered <the
         listener> N coin for 1 food, and <the listener> said no", N the deal's price, and the listener's refusal
         held by the asker. Both are parties to it.
  own, refused  a no withheld for `price` (the line named less coin than the price: nothing was offered at the
         price, so nothing was refused) is no own act of the listener's and no refusal of the day, as the engine's
         TALK_UNCOUNTED and _settle_talk have it.
A world without the key is read as v3p read it. Run with --pre70 research/economy1/play/check-sandbox-buy.py.

v3r (buy-words on engine 100, buy x hands; the buy-bug thread 2026-12-11; Steering 00:11Z: "run check 1 with both `buy`
and `hands` on, under a tool that reads the whole-price note"): where the same typed line handed the seller coin as a
gift (typed-acts' `hands`) and was read as a buy, the sale's `deal` moves only the rest (`coin`) and says what the gift
counted (`paid`); the notes and the claim name the whole price.
  note   "bought 1 food from X for N coin, P of them the coin handed over just before" and "sold 1 food to X for N
         coin, P of them ..." are read against a sale (`deal` wants_to_buy_food that went through) between the two
         whose `coin` is N - P and whose `paid` is P; the plain "bought|sold 1 food ... for N coin" only against a
         sale with no `paid` (as before, `coin` N).
  claim  a sale's "bought" claim names `coin` + `paid`, the whole price.
A world without `hands` holds no `paid` and is read as v3q read it. Run with --pre70
research/economy1/play/check-sandbox-buy-2.py.

v3s (the two-step buy, talk key `buy` with `answers` and `hands`; the buy-bug thread 2026-12-11; Steering 01:09Z "check
1 at 0 with buy+hands+answers on, under a tool that reads the quote line"): a typed line read as a buy is answered by
the engine's quote, which stands with the player's body as an ask (`ask`, action sell_to) until the player's yes, no or
the wait's end.
  note   'I told X: "I can sell you 1 food for N coin. ..."' (the quote, in each of its three wordings, written here
         apart from asiimov/sim_talk.py) is read against the reply and the sell_to ask the seller filed in that tick to
         X: the ask's price is N and the food price in force when X's line was said (the last `said` of X's to the
         seller before the ask), what it says X handed over is the ask's `paid`, and the words are this file's for
         that price and paid (`note/quote`).
  quote  every sell_to ask ends once, by the ask's own wait (ASK_WAIT_TICKS after it) or the log's end: in a sale
         (`deal` wants_to_buy_food citing it, going through at the price less `paid`), a failed sale citing it, or a
         sell_to receipt "declined" or "not taken" citing it (`quote/end`, `quote/coin`, `quote/twice`); and a typed
         sale in a world where quotes stand cites one (`quote/uncited`).
A world without `buy` holds no quote and is read as v3r read it. Run with --pre70
research/economy1/play/check-sandbox-buy-3.py.

split-2 (make work real step 3b, Review's F1; the economy thread 2026-12-10): in a split world the player's buy_good may
name which of the maker's goods it buys (the act's `good`). A failed one's note ("X had no axes to sell") must then name
that good, which must be one X's trade makes, and no other; a buy_good that names none is read as before. Nothing else
differs from c1_ledger-v3o-split.py (sha256 808e5f23), whose notes follow.

split (make work real step 3b, each trade's own tool; the economy thread 2026-12-10): in a world whose goods hold
`split`, one trade makes more than one good (the crafter makes hoes and axes), so "the seller's own good" is no single
good and a need is a good's own name. This file's table gains its own words for hoe and axe. A supply buy's notes are
read against the receipt's own good, which must be one the seller's trade makes; "X had no hoes to sell" must name a
good X's trade makes, and for a villager's run (trade, haggle, barter) the good its latest `trade_due` to X named; a
player's failed buy_good writes no such event, so its note may name any good X makes that the buyer's trade uses
(any X makes where it uses none); the supplier belief is keyed by the good ("supplier:hoe: I get my hoes from X")
and its cause is the holder's last buy of that good; a trade claim words the receipt's good, a refused one any good
the seller makes that the buyer's trade uses. A world without `split` is read as v3o read it.

v3o (make work real step 2, sources and timed work; the economy thread 2026-12-10, Steering 12:22Z "a new shape is
unchecked, not clean"): in a world whose goods hold `work`, a villager whose trade lives by what its source gives
(the woodcutter) is told its living in "# Now": "Cutting wood in the woods gives 1 wood about every 40 minutes; you
live by selling it, at 3 coin each." The sentence is read against the log (class `work`): the holder's trade is the
job of a source that gives a good (genesis), the doing words are this file's own for that kind, the place and the
count are the kind's row, the price is the good's posted price moved by the `good_price` events before the prompt, and
the pace is one this body can have: its own speed (genesis body, pulled to its trade's mean by the pay stake), halved
while the log has it sick, with or without its trade's inputs (the two paces the trade stake gives), over the kind's
effort, in the engine's rounding to tens of minutes and hours. A villager of such a trade whose "# Now" names its
family must carry the sentence once and no wage sentence ("pays N coin"); anyone else must not carry it. A world
without the key is read as v3n read it. Run with --stake goods='{... "work": {...}}'.
v3n (choose-1 Review F1, 2026-12-10): "X was busy and did not answer me" = the asker's failed kin_good receipt
"busy" to X (an ask of kin whose body the player took on the way). Else as v3m.
v3m (choose-1, a villager's mind chooses its economic act; the choose-1 thread 2026-12-10): in a world whose goods
hold `choose`, the notes of a haggle, a barter and an ask of kin for a good, both sides, are read against their
receipts (`haggle`, `barter`, `kin_good`): "got 1 tool from X for 2 coin" and "sold ..." for a haggle as for a sale,
"got 1 tool from X for 1 food" and "sold 1 tool to X for 1 food" for a barter, "X gave me 1 tool when I asked" and
"gave 1 tool to X, who asked", the refusals ("X would not sell me tools for less", "X tried to haggle me down on
tools; I said no", "X would not take food for tools", "X offered me food for tools; I said no", "X would not give me
tools", "did not give X any tools", "X had no tools to spare"), and "X had no tools to sell" after a haggle or a
barter too. 'X came to me and said: "..."' is read against the `said_choose` event, and "I thought: ..." against the
holder's own `choose` call before it (the words its reply's thought began with). A refused haggle, barter or ask of
kin is face to face, as a refused ask is. A world without the key is read as v3l read it.

v3l (economy-1 step 3b, the household's purse; the economy thread 2026-12-10): in a world whose goods hold `purse`,
a buyer short of a good's price is handed the shortfall by a family member. Both notes are read against the `purse`
event of the buyer's: "X paid 2 coin toward my tools" (the buyer's: `from` X, that coin, that good in this file's
own words) and "paid 2 coin toward X's tools" (the giver's). A world without the key is read as v3k read it. Run
with --stake goods='{... "purse": 1}'.

v3k (economy-1 step 3a, the player's side; the economy thread 2026-12-10): the player's own buy at the goods stall
(receipt action "buy_at_stall") writes the same note a villager's does, and is read by the same rule. Its sale to the
stall (sell_at_stall) writes no note, as a maker's surplus sale writes none.
Each world's row also keeps `goods_sent`, the scripted player's goods acts by kind, so a reading can show they ran.
v3j (economy-1 step 3a, the goods stall; the economy thread 2026-12-10): a buy at the goods stall writes the buyer
"bought 2 tools at the market for 2 coin", read against a `stall_buy` receipt of the buyer's that went through, with
those goods in words and that coin. A supply buy's notes are read as before (the receipt's own coin, which is now the
stall's price a unit). The goods stall's price steps are `good_price` events and its sales `sell_good`: the food
stall's `price` and `sell`, which this file follows for the food price, are unchanged. Run with --stake
goods='{... "stall": {"days": 2, "sick_per": 8}}'.

v3i (economy-1 step 2, the player's side; the economy thread 2026-12-09): the player's buy_good is read as a supply
buy is (its receipt's action is "buy_good"; the notes are the run's), a failed one too; and a side of an offer may
count goods, worded from this file's own table ("2 tools", "1 of your remedies"), wherever a side is worded (gift,
ask, offer, traded-with and promise lines, and the claims about them). The player's take_remedy writes the rule's
own note and `spent`; its buy sets the supplier belief as a run does. Run with --pre70
research/economy1/play/check.py, whose scripted player also buys, gives and offers goods (Steering 13:25Z).

v3h (economy-1, the `goods` stake; the economy thread 2026-12-09): in a world whose genesis has goods, a supply
buy's notes name the goods and the coin ("got 2 tools from X for 2 coin", "sold 2 tools to X for 2 coin": the
receipt's `goods` and `coin`, the seller's own good), a failed one "X had no tools to sell" (a trade receipt that
failed with "none to sell" at X, whose trade makes that good), the remedy notes ("took a remedy for the sickness",
"took a remedy X had for the sickness", "gave X my remedy for the sickness": a `spent` on "sick" by the sick one,
`from` whoever held it), and the supplier belief and a trade claim word the input as the maker's good. The goods'
words are this file's own table, not the engine's. A world without goods is read as v3g read it.

v3f (record-lines, engine 82; Steering 2026-12-08 17:08Z, plan/realness-checks.md "Steering on [6]'s attribution"):
(a) the listener's own acts of today and yesterday, derived here from the events alone, in the words of the note the
engine writes the actor (a no in a claim's at hop 0): ask_kin's and ask_food's yes ("gave food to X", "gave 1 food to X,
who asked") and refusal ("X asked me for food, and I said no"), buy_from's refusal ("X asked to buy food from me, and I
said no"), give_food and give_coin ("gave n food to X"), talk-1's and text-1's yes (a `deal` asks_food that moved),
deal-1's met ask with nothing promised and its gift, a plea's no and its lend ("lent 1 food to X; they owe me n coin
<due>"), talk-1's no as the record line counts it, an offer's rolled no that was said, kept, breach and mended (goods,
and the due the clause had at the breach). Classes `own_act_missing` and `own` above. (b) a heard broken word names
whom it was broken to: "to me" where the holder is the one wronged, at any hop; its name one hop on; "to someone"
further out, against the claim behind the belief (the reception from its teller, or hearsay): `belief/victim`, and a
heard line with no one named `belief/victim_blank`; a claim of a broken word held by the one it was broken to says
"me" at any hop, and the hop's own wording there is `claim/victim_not_me`. (c) "No promise stands between you and
them" is false beside the speaker's own unmended broken word to the holder as well (`debt/no_promise_but_one`). The
self-test adds own/name, own/time, own/day, own/drop, own/order, own/more, belief/victim and belief/victim_blank.
Each world's row also carries `answer_tokens`, each answer's own prompt in the engine's tokens (the sum of
assemble_prompt's section counts), for a build's prompt-length change.

v3e (own-promises, #176; promises thread 2026-12-08 08:45Z): an answer's "# My promises" section is read whole
(class `promise`). Each line against the record: "I owe X <goods> <due>." and "I promised to come and find X <due>."
an open clause by the listener to X (goods and due as the clause holds them now, "when we next meet" for a clause left
owed); "I broke my word to X: ..." a breach by the listener to X with no `mended` after it (goods as the breach owed,
due one the clause had); "And N more." N = all such items - 3. Order: newest first (a clause's contract id, a
breach's id), so the first min(all, 3) items are the ones shown: one left out is `promise/left_out`, one out of place
`promise/order`. The section is there only when there is something to list (Steering 08:46Z, head 5747b22): in a
build that has it (contracts.PROMISES_SHOWN) and a world with contracts, an answer prompt whose listener owes
something and has no section is `promise/section_missing`. The self-test (--mutate) changes a name, a number, a due's
day, the "more" count, the order, drops a line, and drops the section.
"""
import argparse
import collections
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from types import SimpleNamespace

TPD = 144
OWN = {"on": False, "acts": False, "cap": None}  # v3e: the build has own-promises' "# My promises"; v3f: record-lines'
# own acts in Earlier, and its cap (set in main)
SLOT_NAMES = {72: "noon", 108: "dusk"}
BROKEN_K = ("broke", "broke_come", "late", "late_come")  # v3f, record-lines (b): "me" to the one wronged, any hop
SAMPLES_PER = 6
GOODS = r"(?:food|coin|coins|berries|berry|flower|flowers)"  # v3: the census reads "9 X" for an amount of goods


ASK_WAIT = 6  # v3s: the hour an ask waits (sim_base.ASK_WAIT_TICKS), this file's own copy


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def hm(t):
    m = (t % TPD) * 10
    return f"{m // 60:02d}:{m % 60:02d}"


def tick_of(day, hh, mm):
    """Days count from 1 in every word the engine writes; ticks are 10 minutes."""
    return (day - 1) * TPD + (hh * 60 + mm) // 10


def due_words(due):
    if due is None:  # v3f: a clause handed at once has no due (the self-test's day-shifted notes reached one)
        return ""
    return f"by {SLOT_NAMES.get(due % TPD, 'bedtime')} on Day {due // TPD + 1}"


def due_said(due, now):
    days = due // TPD - now // TPD
    slot = SLOT_NAMES.get(due % TPD, "bedtime")
    return f"by {slot} today" if days == 0 else f"by {slot} tomorrow" if days == 1 else due_words(due)


# v3g (plans; engines 83-87): a clause with a time says its place and time, not a slot: "in the woods at dusk on Day 2"
PLAN_PLACES = {"market": "at the market", "plaza": "at the plaza", "woods": "in the woods", "field": "at the field",
               "workshop": "at the workshop"}
PLAN_SAID = {"morning": "in the morning", "noon": "at noon", "afternoon": "in the afternoon", "dusk": "at dusk",
             "night": "at night"}
PLAN_WAIT = 6
PL, TM = "(?:" + "|".join(PLAN_PLACES.values()) + ")", "(?:" + "|".join(PLAN_SAID.values()) + ")"
PLX = rf"(?:{PL}|at [A-Z][^.,;:\"]*?'s home)"  # v4-7, two-way (#244): a clause's place may be a home
PW = rf"(?:(?:{PLX} )?(?:{TM} |at \d\d:00 )?on Day \d+|(?:{PLX} )?by \w+ on Day \d+)"  # a clause's time as a note says it
PWS = rf"(?:(?:{PLX} )?(?:{TM} |at \d\d:00 )?(?:today|tomorrow|on Day \d+)|(?:{PLX} )?by \w+ (?:today|tomorrow|on Day \d+)" \
      rf"|when we next meet)"
PLANNED = re.compile(rf"(?:{PL}|{TM})")  # v4-4: a due that names a place or a time of day (v3g's plans), for coverage


# v4-7, two-way (#244): the world's names and homes (each world's Log sets them), for a two-way clause's place
TW = {"names": {}, "home": {}}
TW_WHY = {"place": "the place they named isn't one in the village", "day": "that day is too far off to hold them to",
          "past": "that hour has already passed", "late": "it is too late in the day for it",
          "asleep": "they are asleep at that hour", "away": "you are asleep at that hour",
          "count": "it is more than anyone can be held to", "goods": None,
          "released": None}  # sim_twoway.TW_WHY, this file's own copy (`released`: Review F1 of #244, never said)


INTERP_PLACES = {"market": "the market", "plaza": "the plaza", "woods": "the woods", "field": "the field",
                 "workshop": "the workshop"}  # v4-7: interpret.PLACE_WORDS, this file's own copy
YESNO_WORDS = {"buy_from": "to sell them some food for {price} coin",
               "trade": "to sell them some of what {who} makes"}  # v4-7: sim_typed.YESNO_ASKS, those it says as asked


TW_SHAPE = re.compile(r"at \d\d:00 |'s home")  # v4-7: words only a two-way clause's time has


def tw_place(c):
    """v4-7: a two-way clause's place in words: a map place, or the home of one of the two (the one it is promised
    to first, sim_twoway.tw_x), or None."""
    place = PLAN_PLACES.get(c.get("place"))
    if place is None and c.get("place") is not None:
        owner = next((x for x in (c["to"], c["by"]) if TW["home"].get(x) == c["place"]), None)
        place = f"at {TW['names'][owner]}'s home" if owner is not None else None
    return place


def tw_said(c, d, now=None):
    """v4-7, two-way (#244): a two-way clause's place and window in words where its due is `d` (sim_twoway.tw_x): a
    clock hour ("at 15:00 tomorrow"), a day's waking hours ("on Day 3"), or G2's window by the due's slot; `now` as
    said that tick. A miss would move `at` with the due."""
    if c["tw"] == "soon":
        when = due_words(d) if now is None else due_said(d, now)
    else:
        at = c["at"] + d - c.get("first_due", c["due"])
        days = None if now is None else at // TPD - now // TPD
        day = "today" if days == 0 else "tomorrow" if days == 1 else f"on Day {at // TPD + 1}"
        when = f"at {(at % TPD) // 6:02d}:00 {day}" if c["tw"] == "hour" else day
    return " ".join(x for x in (tw_place(c), when) if x)


def plan_verb(c, whom):
    """v4-7: the verb a promise to come is said with (Contracts._plan_verb): two-way meets at a map place and comes
    to see them anywhere else; a plan with a place meets; any other comes and finds."""
    if c.get("tw") is not None:
        return f"meet {whom}" if c.get("place") in PLAN_PLACES else f"come and see {whom}"
    return f"meet {whom}" if "place" in c else f"come and find {whom}"


def cdue(c, d, now=None):
    """A clause's time in words where its due time is `d`: the place and time of one with `at` (an hour before it
    falls due; a miss moves both), else the slot. `now`: as said that tick ("today", "tomorrow")."""
    if c is not None and c.get("tw") is not None and d is not None:
        return tw_said(c, d, now)  # v4-7, two-way
    if c is None or "at" not in c or d is None:
        return due_words(d) if now is None else due_said(d, now)
    at = d - PLAN_WAIT
    days = None if now is None else at // TPD - now // TPD
    day = "today" if days == 0 else "tomorrow" if days == 1 else f"on Day {at // TPD + 1}"
    time = PLAN_SAID.get(c.get("time"))
    return " ".join(x for x in (PLAN_PLACES.get(c.get("place")), f"{time} {day}" if time else day) if x)


# v4-10, R4 (say it back): this file's own copies of contracts.SAYBACK_PART, SAYBACK_DAY and SAYBACK_LINES (the kinds
# of event a line said aloud is), contracts.PLAN_WINDOW, and sim.TALK_KEEP and sim.LATELY_BUDGET
SB_PART = {"morning": ("this morning", "tomorrow morning"), "noon": ("at noon today", "at noon tomorrow"),
           "afternoon": ("this afternoon", "tomorrow afternoon"), "dusk": ("at dusk today", "at dusk tomorrow"),
           "night": ("tonight", "tomorrow night")}
SB_DAY = ("today", "tomorrow", "the day after tomorrow")
SB_LINES = ("said", "reply", "voiced", "spoke")
PLAN_WINDOW = {"morning": (42, 66), "noon": (66, 78), "afternoon": (78, 102), "dusk": (102, 114), "night": (114, 132)}
TALK_KEEP, LATELY_BUDGET = 6, 150
TALK = {"say_max": 120}  # v4-10: a player's line as a talk keeps it, the checkout's sim_base.SAY_MAX (set in main)
VOIDS = {"on": False}  # v4-10: the checkout's breach names the half it voids (invariants._voids; set in main)
SAYBACK = {"on": False}  # v4-10: the checkout says a booking back (contracts.SAYBACK_TURN; set in main)
REFUSED = {"on": False}  # refgift: a refused typed gift leaves its receiver what came of it (claims.refused_x; in main)


def sayback_words(c, now):
    """v4-10, R4: the line a villager says back as a reading books its clause `c` at tick `now`, in this file's own
    words; None where its goods or its place have none here. What it will do: meet the player at the clause's place,
    come and find them, or bring them its goods (at its place); when: its hour's part of the day today or tomorrow,
    the time and the day's name further off, "right away" for a place with no time of day, else by its due's slot."""
    place = PLAN_PLACES.get(c.get("place"))
    if c.get("place") is not None and place is None:
        return None
    if c["kind"] == "come":
        do = f"meet you {place}" if place else "come and find you"
    else:
        w = side_words(c.get("what") or {})
        if not w:
            return None
        do = f"bring you {w}" + (f" {place}" if place else "")
    if "at" in c:
        days = c["at"] // TPD - now // TPD
        if c.get("time") is None:
            when = "right away"
        elif c["time"] not in SB_PART:
            return None
        elif days in (0, 1):
            when = SB_PART[c["time"]][days]
        else:
            when = f"{PLAN_SAID[c['time']]} on Day {c['at'] // TPD + 1}"
    else:
        days = c["due"] // TPD - now // TPD
        slot = SLOT_NAMES.get(c["due"] % TPD, "bedtime")
        when = f"by {slot} {SB_DAY[days]}" if 0 <= days < len(SB_DAY) else due_words(c["due"])
    return f"Then I'll {do} {when}."


def gift_count(d, w):
    """v4-11, Part B: how much of a give receipt (data `d`, good `w`) was a gift: all of it, or, where it was paid
    toward a debt (why "paid"), what was past that debt (Contracts._pay)."""
    return (d.get(w) or 0) - (d.get("pays") or 0) if d.get("why") == "paid" else d.get(w)


def promise_words(c, w, now):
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


def side_words(side, yours=False):
    """One side of an offer in words ("1 food and 2 coin"; "1 of your food"); None where things are in it (their
    kinds aren't read here: any words are taken)."""
    if side.get("things"):
        return None
    parts = [f"{side[k]} of your {k}" if yours else f"{side[k]} {k}" for k in ("food", "coin") if side.get(k)]
    parts += [f"{side[g]} of your {GOOD_WORDS[g][2]}" if yours else good_count(g, side[g])  # v3i
              for g in GOOD_WORDS if side.get(g)]
    if not parts:
        return ""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def empty(side):
    return not side.get("food") and not side.get("coin") and not side.get("things") \
        and not any(side.get(g) for g in GOOD_WORDS)  # v3i: a side of goods is no empty side


def terms(give, want, later):
    """contracts._terms(yours False, said False), from an `offered` event's sides: (g, w)."""
    due = due_words(later["due"])

    def side(now, then):
        a = side_words(now) if not empty(now) else ""
        b = side_words(then) if then else ""
        if a is None or b is None:
            return None
        parts = ([a + " now"] if a else []) + ([b + " " + due] if b else [])
        return " and ".join(parts)
    return side(give, later["give"]), side(want, later["want"])


GOOD_WORDS = {"wood": ("1 wood", "%d wood", "wood"), "tools": ("1 tool", "%d tools", "tools"),
              "hoe": ("1 hoe", "%d hoes", "hoes"), "axe": ("1 axe", "%d axes", "axes"),  # split: step 3b's goods
              "remedy": ("1 remedy", "%d remedies", "remedies")}  # v3h: the checker's own words for economy-1's goods
WORK_SAYS = {"tree": "Cutting wood", "plot": "Working the plot"}  # v3o: the checker's own words for work at a source
WORK_RX = re.compile(r"(?P<doing>[A-Z][a-z]+(?: [a-z]+)*) in the (?P<place>\w+) gives (?P<w>[^.;]+?) about every "
                     r"(?P<every>\d+ minutes|hour|\d+ hours); you live by selling it, at (?P<p>\d+) coin each\.")
# v3q, buy-words: the talk moves whose no the engine files as a claim on the answer, and the withheld reasons
# Talk._settle_talk returns on before any claim (a no that refused nothing)
TALK_NO = ("asks_food", "wants_to_buy_food")
TALK_UNCOUNTED_NO = ("food", "coin", "undecided", "apart", "price")
# v3p, living-1: this file's own words for a moment waited for, and the engine's hours for noon and dusk
LIFE_WAIT = {"noon": "at noon", "dusk": "at dusk", "hungry": "when I am hungry", "free": "when my work is done"}
LIFE_WHEN = {"it is noon": "noon", "it is dusk": "dusk", "you are hungry": "hungry", "your work is done": "free"}
LIFE_HOUR = {"noon": 72, "dusk": 108}
LIFE_OCCASION = 12  # ticks a line said to a villager stays answerable (two hours)
LIFE_REMIND = "remind asks the person in target, who is here, for what they owe you"
CORE_OUT = re.compile(r" \(What came of it: (.*)\)$")  # v4-4-core
# remembered days (the mind thread): leads as a world whose `memory` stake has `days` names them, and the stake-less one's
DAYS_OLD = re.compile(r"^- day (\d+) (\d\d):(\d\d)(?= |$)")
DAYS_NAMED = re.compile(r"^- (today|yesterday|Day (\d+)) (\d\d):(\d\d)(?= |$)")
DAYS_TOLD = re.compile(r"^- (Today|Yesterday|Day (\d+)): ")
DAYS_AT = re.compile(r"\b(?:(today|yesterday)|on Day (\d+)) at (\d\d):(\d\d)\b")
DAYS_MORE = re.compile(r"^- And \d+ more\.$")
DAYS_HEADS = ("# Earlier", "# Today", "# Core memories", "# What I've been told")
DAWN_ABOUT = 3


def core_at(tick):
    return f"on Day {tick // TPD + 1} at {hm(tick)}"


QUOTE = {"ends": ("declined", "not taken")}  # quote-apart: verbs.QUOTE_END where the checkout has it
FEEL_MOOD_WHYS = ("gift", "repaid", "came", "came_late", "refused", "let_down", "no_show", "rob_tried", "robbed")
FEEL_PLAIN = ("tells", "other")
FEEL_NOTHING = "Nothing changes hands in this talk."


def plain_all():
    """v4-4-plain: the checkout gives every listener living-3's plain-talk gate (engine 111, sim_typed.NOTHING_CHANGES)."""
    return "NOTHING_CHANGES" in vars(sys.modules.get("asiimov.sim_typed") or sys)


def dawn_about_on():
    """v4-6: the checkout's living dawn speaks of the people its latest causes name (#237, sim_living.DAWN_ABOUT)."""
    return "DAWN_ABOUT" in vars(sys.modules.get("asiimov.sim_living") or sys)


FEEL_CAUSE = {  # living-3: the occasion's words for each why, as a pattern with X's name
    "gift": r"{w} gave you (?P<x>.+)", "refused": r"{w} refused to share food with you", "robbed": r"{w} robbed you",
    "rob_tried": r"{w} tried to rob you", "let_down": r"{w} did not hand you the (?P<x>.+) they promised you",
    "repaid": r"{w} handed you the (?P<x>.+) they owed you", "came": r"{w} came to find you, as they promised",
    "came_late": r"{w} came to find you late, making good their word", "no_show": r"{w} never came, though they promised you"}


def feel_trust(t):
    return ("You have no reason yet to trust them or not." if t is None else "You don't trust them." if t <= -300
            else "You are not sure you can count on them." if t < 0 else "You trust them a little." if t < 300
            else "You trust them.")


def feel_known(n):
    return ("You have hardly talked with them." if not n else "You have talked with them on one day." if n == 1
            else f"You have talked with them on {n} days.")


def feel_mood(m):
    return ("You feel low." if m <= -300 else "You feel a little low." if m < -100 else "You feel steady." if m <= 100
            else "You feel good." if m < 300 else "You feel very good.")


def notice_words(aff):
    """v4-5: the relation an occasion of someone here names, as Sim._notice words it from the holder's affinity."""
    return ("are fond of" if aff >= 600 else "like" if aff >= 200 else "can't stand" if aff <= -600
            else "dislike" if aff <= -200 else "care about")


WANT_NEED = {"you are hungry with no food, and carry enough coin to buy some.": "hungry_coin",  # v4-7-wants
             "you are hungry and have no food.": "hungry", "you are tired.": "tired", "you feel lonely.": "lonely"}
KEEP_LINE = "- keep: yes if you will keep the promise this turn is about, no if you will not."  # v4-8-wants-c
AIMON_LINE = ("- aim_on: if that aim is about what is owed between you and them, which side it is about; else none. "
              "Once nothing is owed on that side, the aim ends.")  # aim_on
AIMON_SIDE = re.compile(r"^what I owe (?P<mine>.+)$|^what (?P<theirs>.+) owes me$")
AIMON_LINES = {"goods": AIMON_LINE,  # aim_comes: the line for what a turn offers
               "comes": ("- aim_on: if that aim is about a promise to come between you and them, which one it is about; "
                         "else none. Once that promise is over, kept or broken, the aim ends."),
               "both": ("- aim_on: if that aim is about what is owed between you and them, or about a promise to come "
                        "between you, which one it is about; else none. Once nothing is owed on that side, or that "
                        "promise is over, kept or broken, the aim ends.")}
AIMCOMES_SIDE = re.compile(r"^my promise to come to (?P<mine>.+)$|^(?P<theirs>.+)'s promise to come to me$")
HUNGER_OCC = {"you are hungry and have no food": False,  # v4-5: hunger occasions, by whether they say coin enough
              "you are hungry with no food, and carry enough coin to buy some": True}


def feel_warmth(aff):
    w = ("you dislike them" if aff <= -200 else "you are wary of them" if aff < 0 else
         "you have no strong feeling about them" if aff < 150 else "you like them" if aff < 400 else "you are close to them")
    return w[0].upper() + w[1:] + "."


def feel_when(tick, now):
    d, nd, m = tick // TPD, now // TPD, (tick % TPD) * 10
    return f"today at {m // 60:02d}:{m % 60:02d}" if d == nd else "yesterday" if d == nd - 1 else f"on Day {d + 1}"


LIFE_SETTLE = "settle hands the person in target, who is here, what you promised them and still owe, now"  # living-2
LIFE_SELF = ("self", "both")  # triggers under which a villager sets its own moments
WAGE_RX = re.compile(r"Working at the \w+ pays \d+ coin about every")
OLD_INPUT = {"farmer": "seed and feed", "crafter": "tools", "trader": "goods", "healer": "care", "guard": "watch"}


def good_bare(g):
    return GOOD_WORDS[g][2]


def good_count(g, n):
    one, many, _ = GOOD_WORDS[g]
    return one if n == 1 else many % n


class Log:
    """What the log holds up to an event index, built from the events alone, in order."""

    def input_word(self, role):
        """What a trade sells as another's input, in words: its good in a goods world (v3h), else trade-1's name."""
        if self.goods:
            if self.split and role in self.goods:  # split: a split world's need is the good's own name
                return GOOD_WORDS[role][2]
            return GOOD_WORDS[self.good_of[role]][2] if role in self.good_of else None
        return OLD_INPUT.get(role)

    def sells(self, seller, buyer=None):
        """split: the goods `seller`'s trade makes, in this file's order; with `buyer`, those of them the buyer's trade
        uses, where it uses any (the good a buy with no run behind it is about)."""
        made = [g for g in GOOD_WORDS if g in self.goods and self.goods[g]["maker"] == self.role.get(seller)]
        mine = [g for g in made if buyer is not None and self.role.get(buyer) in self.goods[g].get("users", ())]
        return mine or made

    def run_need(self, buyer, seller, before):
        """split: the need the buyer's latest `trade_due` to `seller` before event `before` named, or None."""
        for j in range(before - 1, -1, -1):
            e = self.ev[j]
            if e.kind == "trade_due" and e.actor == buyer and e.data.get("to") == seller:
                return e.data.get("need")
        return None

    def __init__(self, events, genesis, price0):
        self.ev = events
        self.n = 0
        pop = genesis.data["population"]
        self.names = {a["id"]: a["name"] for a in pop["agents"]}
        self.ids = {v: k for k, v in self.names.items()}
        self.role = {a["id"]: a["role"] for a in pop["agents"]}
        # v3h, economy-1: the world's goods (genesis), and the good each trade makes
        self.goods = (pop.get("stakes", {}).get("goods") or {}).get("items") or {}
        self.split = "split" in (pop.get("stakes", {}).get("goods") or {})  # split: one trade, more than one good
        self.good_of = {}
        for g in [g for g in GOOD_WORDS if g in self.goods] + [g for g in self.goods if g not in GOOD_WORDS]:
            self.good_of.setdefault(self.goods[g]["maker"], g)  # the first a trade makes (v3o: its one good)
        # v3o, make work real: the work key's rows, each good's price in force, and what the pace is made of
        st = pop.get("stakes", {})
        self.work = (st.get("goods") or {}).get("work") or {}
        self.gprice = {g: row["price"] for g, row in self.goods.items()}
        self.gprice_was = {}  # good -> (tick of its last step, the price before it)
        self.body = {a["id"]: a["body"]["strength"] * a["body"]["stamina"] // 1000 for a in pop["agents"] if "body" in a}
        self.pull = (st.get("pay") or {}).get("pull_pct")
        self.trade_pct = st.get("trade") or {}
        self.family_of = {a["id"]: a.get("family") for a in pop["agents"]}
        self.fam = {}
        for f in pop["families"]:
            for m in f["members"]:
                self.fam[m] = set(f["members"])
        TW["names"] = dict(self.names)  # v4-7, two-way: a home is named for its owner
        TW["home"] = {m: f["home"] for f in pop["families"] for m in f["members"] if "home" in f}
        self.unheld = collections.defaultdict(list)  # v4-7: (by, to) -> [unheld event ids], two-way's slots it can't hold
        self.interp = collections.defaultdict(list)  # v4-7: pair -> [(speaker, line event)] lines interpret read
        self.asks_open = {}  # v4-7: ask id -> its event, until an event cites it (Talk._settle_ask)
        self.quote = (pop.get("stakes", {}).get("relay") or {}).get("quote", [120, 60, 30])
        # v3, relay-4: with the relay stake's `hearsay` part a claim passes on past its last quoted hop as hearsay
        self.hearsay = (pop.get("stakes", {}).get("relay") or {}).get("hearsay")
        self.promising = pop.get("stakes", {}).get("contracts") is not None  # v3e: a world with promises
        self.price = price0
        self.px = {}  # event id -> food price in force as it was written
        self.at = collections.defaultdict(list)  # tick -> event ids
        self.contact = {}  # (a, b) -> first event id of face-to-face contact (both ways)
        self.possessed = set()
        self.src = {}  # (holder, giving event) -> (origin, hops, teller, relay)
        self.recv = collections.defaultdict(list)  # holder -> [(giving event, origin, hops, teller, relay)]
        self.party = collections.defaultdict(list)  # agent -> events it is a party to (claim origins first-hand)
        self.intent_ends = collections.defaultdict(list)  # v4-5: agent -> (event, kind, goal, why) of its intents' ends
        self.reply_to = {}  # v3q: a talk move's answer -> the reply that said no to it
        self.contracts = {}  # contract id -> {"parties", "clauses": [{by,to,kind,what,due,state,dues,first_due}]}
        self.breach_of = {}  # breach id -> (contract, clause)
        self.mended = {}  # breach id -> mended id
        self.tells = collections.defaultdict(list)  # (h, to, for) -> [tell ids]
        self.ends = collections.defaultdict(list)  # (h, to, for) -> [(event id, "told"|"lapsed")]
        self.comes = collections.defaultdict(list)  # (h, to) -> [come ids]
        self.come_end = {}  # come id -> (event id, "came"|"lapsed")
        self.deliver = collections.defaultdict(list)  # (x, for) -> [(told id, tell id)] tells delivered to x
        self.tell_ask = {}  # tell id -> ask
        self.sleeps = collections.defaultdict(list)  # agent -> [sleep event ids]
        self.core_refs = collections.defaultdict(list)  # v4-4-core: agent -> one list of [contract, clause] a core line
        self.thefts = collections.defaultdict(list)  # (thief, victim) -> [receipt ids]
        self.gossip = collections.defaultdict(list)  # (x, key) -> [(talk id, teller)]
        self.trades = collections.defaultdict(list)  # buyer -> [(receipt id, supplier)]
        self.talk_deals = collections.defaultdict(list)  # (giver, to, day) -> [deal ids] talk-1/typed deals that moved
        self.offered = collections.defaultdict(list)  # (offerer, to) -> [offered ids]
        self.voiced = collections.defaultdict(list)  # (teller, listener) -> [(voiced pass id, claim origin)] in reach
        self.talks = collections.defaultdict(list)  # v4-10: pair (sorted) -> [(tick, speaker, words, id, kind)] said aloud
        self.voids_bad = []  # v4-10, breach-voids: (event id, why) a breach's `voids` or a voided half disagrees
        self.voids_wait = {}  # v4-10: (contract, clause) -> breach id, an open half its breach didn't void, kept alone next
        self.voids_n = collections.Counter()  # v4-10: breaches that voided a half (named), and that left one kept alone
        self.paid = collections.defaultdict(list)  # v4-11, Part B: (contract, clause) -> [(receipt id, good, pays)]
        self.paid_bad = []  # v4-11: (event id, why) where a paid receipt or a kept's or mended's payments disagree
        self.sick = collections.defaultdict(list)  # agent -> [(event id, "sick"|"recover")]
        self.fires = []  # fire event ids
        self.fails = collections.defaultdict(list)  # agent -> failed receipt ids
        self.pleas = collections.defaultdict(list)  # v3, contract-3: (asker, asked) -> [plea ids]
        self.plea_voiced = collections.defaultdict(list)  # v3: plea id -> [voiced ids, turn plea, in reach]
        self.own = collections.defaultdict(list)  # v3f: holder -> [(event id, tick, words)] its own acts, in log order
        # v3p, living-1: the stake, who a player holds now, lines villagers said, the moments each waits for
        self.living = st.get("living")
        self.talk_hands = bool((st.get("talk") or {}).get("hands"))  # living-3
        self.held = set()
        self.spoke = collections.defaultdict(list)  # (speaker, listener) -> [spoke ids]
        self.waits = collections.defaultdict(list)  # agent -> [{when, who, do, tick, event}] in the engine's order
        self.fired = {}  # trigger id -> the moment it took, or None where the log held none
        self.tensions = collections.defaultdict(list)  # living-2: (agent, tension key) -> [trigger ids]
        self.seeks = collections.defaultdict(list)  # agent -> [(receipt id, whom, its turn's event)]
        self.wakes = collections.defaultdict(list)  # agent -> [wake ticks]
        self.feels = collections.defaultdict(list)  # living-3: holder -> [life events that move a feeling]
        self.hands = collections.defaultdict(list)  # living-3: said id -> [mind_hands events reading it]
        self.gift_refused = []  # refgift: [(receipt id, said id, outcome words, why, good, count, giver, to)] in log order
        self.refused_line = collections.defaultdict(list)  # refgift: said id -> [(receipt id, outcome words)]
        self.days = bool((st.get("memory") or {}).get("days"))  # remembered days: the `memory` stake's row
        self.own_today = bool((st.get("memory") or {}).get("today"))  # 3a: the `memory` stake's row `today`
        self.own_quiet = set()  # 3a: the own acts (by event) that write their doer no note: a no, but a plea's
        self.own_worded = set()  # 3a: those whose note says them in other words (a meeting at a place, a wait alone, a
        # part payment, a payment with more given)
        self.aim_on = bool((st.get("living") or {}).get("aim_on"))  # aim_on: the living stake's row
        self.aim_comes = bool((st.get("living") or {}).get("aim_comes"))  # aim_comes: its row, on aim_on's key
        self.asking, self.decided = {}, {}  # v4-8-wants-c: (contract, clause) -> its `deciding`, its `resolved`
        self.took, self.reask_bad = collections.defaultdict(list), []  # switch: agent -> its possess ids; asks again
        self.cause = bool((pop.get("stakes", {}).get("contracts") or {}).get("cause"))  # v4-8-wants-c: the key
        self.aims = collections.defaultdict(list)  # v4-7-wants: agent -> [{who, do, since, event}] held, as set
        self.wanted = collections.defaultdict(list)  # v4-7-wants: (agent, key) -> [want and aim trigger ids]

    def interp_said(self, sp, li, eid):
        """v4-7: a line interpret's reading was filed for, said by `sp` to `li` (Interpret._interp_said)."""
        self.interp[tuple(sorted((sp, li)))].append((sp, eid))

    def lives_by(self, role):
        """v3o: (kind, row) of the source whose good `role` lives by selling, or None."""
        return next(((k, row) for k, row in sorted(self.work.get("sources", {}).items())
                     if row.get("job") == role and "good" in row), None)

    def paces(self, h, effort):
        """v3o: the words "about every ..." can carry for body `h` over `effort` as the log stands: its speed, sick
        or not, with and without its trade's inputs."""
        r = self.body[h]
        if self.pull is not None and self.role[h] not in ("child", "elder"):
            xs = [self.body[i] for i, role in self.role.items() if role == self.role[h]]
            total, n = sum(xs), max(1, len(xs))
            r = (self.pull * total + (100 - self.pull) * n * r + 50 * n) // (100 * n)
        if self.sick[h] and self.sick[h][-1][1] == "sick":
            r //= 2
        rates = [r]
        if self.trade_pct:
            rates = [r * self.trade_pct["slow_pct"] // 100, r * (100 + self.trade_pct["gain_pct"]) // 100]
        out = set()
        for x in rates:
            mins = max(10, -(-effort // max(1, x)) * 10)
            out.add(f"{mins} minutes" if mins < 60 else "hour" if mins < 90 else f"{(mins + 30) // 60} hours")
        return out

    def name(self, i):
        return self.names.get(i)

    def sync(self, upto):
        while self.n < upto and self.n < len(self.ev):
            self._take(self.ev[self.n])
            self.n += 1

    def _refused(self, e):
        """refgift: a give receipt, not ok, citing the `hands` reading of a player's line that read a "gives now" of
        the receipt's good that pays nothing back (Typed._gift_refused): kept by that line, with the words its `said`
        claims carry after their quote from then on, in this file's own words."""
        m, d = self.ev[e.parents[0]], e.data
        r = m.data.get("read") or {}
        g, n = r.get("hands"), r.get("count")
        if not m.parents or r.get("act") != "gives now" or r.get("owed") != "no" or g not in ("food", "coin") \
                or d.get("action") != f"give_{g}":
            return
        why = d.get("why")
        x = ("but nothing changed hands" if why != f"no {g} to give" else
             f"but had no {g} to hand over, so nothing changed hands" if n == "all" else
             f"but didn't have the {n} {g} to hand over, so nothing changed hands")
        self.gift_refused.append((e.id, m.parents[0], x, why, g, n, e.actor, d.get("to")))
        self.refused_line[m.parents[0]].append((e.id, x))

    def outcome_of(self, o, before):
        """refgift: the words a `said` claim of line `o` carries after its quote, as the log stands before event
        `before`: those of the line's last refusal by then, else none ("")."""
        xs = [x for rid, x in self.refused_line.get(o, ()) if rid < before]
        return xs[-1] if xs else ""

    def _wait(self, a, tr, keep=False):
        """v3p: a moment `a` waits for joins its list: a newer one for the same moment replaces the older (a kept
        one only joins), and the list holds the stake's `waits` at most, the newest."""
        cap = (self.living or {}).get("waits", 4)
        rest = self.waits[a] if keep else [x for x in self.waits[a] if (x["when"], x["who"]) != (tr["when"], tr["who"])]
        self.waits[a] = (rest + [tr])[-cap:]

    def _meet(self, a, b, i):
        if a is None or b is None or a == b:
            return
        self.contact.setdefault((a, b), i)
        self.contact.setdefault((b, a), i)

    def met(self, a, b, before):
        """Whether a and b are family or had face-to-face contact in an event before `before`."""
        return b in self.fam.get(a, ()) or self.contact.get((a, b), 10 ** 12) < before

    def _take(self, e):
        k, d, i = e.kind, e.data, e.id
        self.px[i] = self.price
        self.at[e.tick].append(i)
        if k == "receipt" and not d.get("ok") and e.parents and self.ev[e.parents[0]].kind == "mind_hands":
            self._refused(e)  # refgift: a typed gift the engine refused
        if self.asks_open and not k.startswith("mind_"):  # v4-7: an ask stands until the event that settles it
            for p in e.parents:  # cites it (Talk._settle_ask, _quote_settle); a reading of the player's line that
                self.asks_open.pop(p, None)  # cites it (mind_yesno) settles nothing
        if k == "ask":
            self.asks_open[i] = e
        if k == "price":
            self.price = d["price"]
        elif k == "good_price":  # v3o: a good's price steps with its stall's stock
            self.gprice_was[d["good"]] = (e.tick, self.gprice.get(d["good"]))
            self.gprice[d["good"]] = d["price"]
        elif k == "possess":
            self.possessed.add(d.get("agent"))
            self.took[d.get("agent")].append(i)  # switch
            self.held.add(d.get("agent"))
        elif k == "release":  # v3p
            self.held.discard(d.get("agent"))
        elif k == "spoke":  # v3p, living-1: a villager's own line to someone with it
            self._meet(e.actor, d["to"], i)
            self.spoke[(e.actor, d["to"])].append(i)
        elif k == "wake":
            self.wakes[e.actor].append(e.tick)
        elif k in ("intent_done", "intent_failed"):  # v4-5: by the goal its intent_set gave
            it = self.ev[e.parents[0]] if e.parents else None
            goal = it.data.get("goal") if it is not None and it.kind == "intent_set" else None
            self.intent_ends[e.actor].append((i, k, goal, d.get("why")))
        elif k == "life" and "feel" in d:  # living-3: a feeling moved
            self.feels[e.actor].append(e)
        elif k == "mind_hands" and e.parents:  # living-3: a reading of a player's line
            self.hands[e.parents[0]].append(e)
        elif k == "life" and ("aim" in d or "aim_end" in d):  # v4-7-wants: an intention set, or ended
            if "aim" in d:
                self.aims[e.actor].append({**d["aim"], "event": i})
            else:
                self.aims[e.actor] = [x for x in self.aims[e.actor] if x["event"] != d["aim_end"].get("set")]
        elif k == "life":  # v3p: moments set, and moments lapsed
            for tr in ([d["wait"]] if "wait" in d else []) + list(d.get("waits", [])):
                self._wait(e.actor, tr)
            if "lapsed" in d:
                self.waits[e.actor] = [x for x in self.waits[e.actor] if x["event"] not in d["lapsed"]]
        elif k == "trigger" and d["when"] == "tension":  # living-2: the ledger woke it; no moment is taken
            self.tensions[(e.actor, d.get("key"))].append(i)
            self.fired[i] = None
        elif k == "trigger" and d["when"] in ("want", "aim"):  # v4-7-wants: what it holds woke it; no moment is taken
            self.wanted[(e.actor, d.get("key"))].append(i)
            self.fired[i] = None
        elif k == "trigger":  # v3p: a moment came, and its turn was filed
            got = next((x for x in self.waits[e.actor] if (x["event"], x["when"], x["who"], x["do"])
                        == (d["set"], d["when"], d["who"], d["do"])), None)
            self.fired[i] = got
            if got is not None:
                self.waits[e.actor].remove(got)
        elif k in ("talk", "meet", "said", "reply", "offered", "snub"):
            self._meet(e.actor, d.get("with"), i)
            if k == "said":
                self.party[e.actor].append(i)
                self.party[d["with"]].append(i)
        elif k == "deal":
            if d.get("ok"):
                self._meet(d.get("from"), d.get("to"), i)
            for p in {e.actor, d.get("from"), d.get("to")} - {None}:
                self.party[p].append(i)
            if d.get("ok") and d.get("move") in ("asks_food", "wants_to_buy_food"):
                self.talk_deals[(d["from"], d["to"], e.tick // TPD)].append(i)
        elif k == "receipt":
            if "kept" in d:  # v3p: a turn that landed silent keeps the moment it was for
                took = [x for j, x in self.fired.items() if x is not None and self.ev[j].actor == e.actor
                        and x["event"] == d["kept"]]
                if took:
                    self._wait(e.actor, took[-1], keep=True)
            if d.get("action") == "seek" and d.get("ok") and e.parents and self.ev[e.parents[0]].kind == "mind_turn":
                try:  # whom: the name its reply gave as the target (the receipt of a seek names nobody)
                    whom = self.ids.get(json.loads(self.ev[e.parents[0]].mind["raw_output"]).get("target"))
                except (TypeError, ValueError, AttributeError, KeyError):
                    whom = None
                self.seeks[e.actor].append((i, whom, e.parents[0]))
            to = d.get("to", d.get("victim"))
            if d.get("ok") and to is not None and d.get("action") not in ("say", "hail", "tell", "seek", "go_to", "steal"):
                self._meet(e.actor, to, i)
            if d.get("action") == "steal" and d.get("noticed") and to is not None:  # seen, caught or not
                self._meet(e.actor, to, i)
            if d.get("action") in ("ask_food", "ask_kin", "buy_from", "haggle", "barter", "kin_good") \
                    and d.get("why") in ("refused", "kin refused", "nothing to spare"):
                self._meet(e.actor, to, i)
            if to is not None:
                self.party[e.actor].append(i)
                self.party[to].append(i)
            if d.get("action") == "steal" and d.get("victim") is not None:
                self.thefts[(e.actor, d["victim"])].append(i)
            if d.get("action") in ("trade", "buy_good") and d.get("ok"):  # v3i: the player's buy sets the belief too
                self.trades[e.actor].append((i, d["to"]))
        elif k in ("kept", "mended", "breach", "told", "handed"):
            if k in ("kept", "mended", "told", "handed"):
                self._meet(e.actor, d.get("to"), i)
            self.party[e.actor].append(i)
            self.party[d["to"]].append(i)
        elif k == "contract":
            self.contracts[i] = {"parties": d["parties"], "proposed": d.get("proposed"), "vow": d.get("vow"), "bring": d.get("bring"),
                                 "twoway": d.get("twoway"),  # v4-7
                                 "clauses": [{**c, "dues": [c["due"]], "first_due": c["due"],
                                              "terms": dict(c.get("what") or {})}  # v4-11: as made
                                             for c in d["clauses"]]}
            self._meet(d["parties"][0], d["parties"][1], i)
        elif k == "unheld":  # v4-7, two-way: a promise the world can't hold, and why
            self.unheld[(e.actor, d["to"])].append(i)
        elif k == "plea":  # v3, contract-3: x asked y for food, face to face in a talk, settled by rule
            self._meet(e.actor, d["to"], i)
            self.party[e.actor].append(i)
            self.party[d["to"]].append(i)
            self.pleas[(e.actor, d["to"])].append(i)
        elif k == "sleep":
            self.sleeps[e.actor].append(i)
            new = d.get("refs") or [[] for _ in range(d.get("promoted", 0))]
            self.core_refs[e.actor] = (self.core_refs[e.actor] + new)[-6:]
        elif k == "mind_answer" and isinstance(d.get("deal"), dict) and d["deal"].get("move") == "offer":
            off = next((p for p in e.parents if self.ev[p].kind == "offered"), None)  # a refused offer's claim
            self.party[e.actor].append(i)
            if off is not None:
                self.party[self.ev[off].actor].append(i)
        elif k == "mind_answer" and isinstance(d.get("deal"), dict) and d["deal"].get("move") in TALK_NO:
            self.party[e.actor].append(i)  # v3q: a talk move's no is filed on the answer; the asker joins at the reply
        if k == "reply" and d.get("answer") == "no":  # v3q (its own test: `reply` has a branch above)
            ans = next((p for p in e.parents if self.ev[p].kind == "mind_answer"), None)
            if ans is not None and (self.ev[ans].data.get("deal") or {}).get("move") in TALK_NO:
                self.reply_to[ans] = i
                self.party[d["with"]].append(ans)
        if k == "offered":
            self.offered[(e.actor, d["with"])].append(i)
        if k in ("kept", "breach", "mended", "missed"):
            rec = self.contracts.get(d["contract"])
            if rec is not None:
                c = rec["clauses"][d["clause"]]
                if k in ("kept", "mended"):  # v4-11, Part B: it names the gives that paid toward it, exactly
                    want = [r for r, _, _ in self.paid.get((d["contract"], d["clause"]), ()) if r < i]
                    if d.get("payments", []) != want:
                        self.paid_bad.append((i, f"{k} names payments {d.get('payments', [])}, the log has {want}"))
                if VOIDS["on"] and c.get("voided"):  # v4-10, breach-voids: a half its breach voided ends there
                    self.voids_bad.append((i, f"{k} on a half its breach voided"))
                if VOIDS["on"] and k == "kept":  # v4-10: a half its breach didn't void is kept alone, in that tick
                    w = self.voids_wait.pop((d["contract"], d["clause"]), None)
                    if w is not None and self.ev[w].tick != e.tick:
                        self.voids_bad.append((w, "its open half was kept alone a tick later"))
                if k == "kept":
                    c["state"], c["event"], c["what"] = "done", i, dict(c["terms"])  # v4-11: a clause settled holds
                elif k == "breach":  # its terms again (Part B: Contracts._perform, _breach)
                    c["state"], c["event"], c["what"] = "broken", i, dict(c["terms"])
                    self.breach_of[i] = (d["contract"], d["clause"])
                    m = next((x for x in rec["clauses"] if x.get("mine") and x["state"] == "open"), None)
                    if m is not None:  # v4-9: the player's half falls away (Contracts._mine_after "broke": void, no
                        m["state"], m["event"] = "void", i  # event); a body that stood there is kept alone, next
                    if VOIDS["on"]:  # v4-10, breach-voids: the breach names the half it voids (its index), exactly
                        j = next((n for n, x in enumerate(rec["clauses"]) if x is m), None)
                        if d.get("voids") is not None:
                            if d["voids"] != j:
                                self.voids_bad.append((i, f"voids clause {d['voids']}, the open half is {j}"))
                            else:
                                m["voided"] = 1
                                self.voids_n["named"] += 1
                        elif j is not None:
                            self.voids_wait[(d["contract"], j)] = i
                            self.voids_n["kept_alone"] += 1
                elif k == "mended":
                    self.mended[d["breach"]] = i
                elif k == "missed":
                    if d.get("due") is None:
                        c["owed"] = 1
                    else:
                        c["due"] = d["due"]
                        c["dues"].append(d["due"])
                        if d["clause"] == 0:  # v4-8: the player's half of a meeting (`mine`, plans-2a) takes the
                            for m in rec["clauses"][1:]:  # villager's moved hour, while both are open (Contracts)
                                if m.get("mine") and m["state"] == "open":
                                    m["due"] = d["due"]
                                    m["dues"].append(d["due"])
        if k == "deciding":  # v4-8-wants-c: the rule asked a wanting villager about a promise of its own
            dec = self.decided.pop((d["contract"], d["clause"]), None)  # switch: asked again, it is undecided again,
            if dec is not None and not any(dec < p < i for p in self.took[e.actor]):  # only once a possess of its body
                self.reask_bad.append((i, f"put again while its decision at event {dec} stands"))  # dropped that
            self.asking[(d["contract"], d["clause"])] = i
        elif k == "resolved":  # v4-8-wants-c: and the promise was decided, by its turn or by its rule
            self.decided[(d["contract"], d["clause"])] = i
        if k == "tell":
            self.tells[(e.actor, d["to"], d["for"])].append(i)
            self.tell_ask[i] = d.get("ask")
        elif k == "told":
            self.ends[(e.actor, d["to"], d["for"])].append((i, "told"))
            tell = next((p for p in e.parents if self.ev[p].kind == "tell"), None)
            self.deliver[(d["to"], d["for"])].append((i, tell))
        elif k == "lapsed":
            self.ends[(e.actor, d["to"], d["for"])].append((i, "lapsed"))
        elif k == "come":
            self.comes[(e.actor, d["to"])].append(i)
        elif k in ("came", "come_lapsed"):
            if k == "came":
                self._meet(e.actor, d.get("to"), i)
            src = next((p for p in e.parents if self.ev[p].kind == "come"), None)
            if src is not None:
                self.come_end[src] = (i, "came" if k == "came" else "lapsed")
        if k in ("sick", "recover"):
            self.sick[e.actor].append((i, k))
        elif k == "fire":
            self.fires.append(i)
        elif k == "receipt" and not d.get("ok"):
            self.fails[e.actor].append(i)
        if k == "voiced" and d.get("turn") == "pass" and not d.get("apart"):
            self.voiced[(e.actor, d["to"])].append((i, d["claim"]))
        if k == "voiced" and d.get("turn") == "plea":
            self.plea_voiced[d["plea"]].append(i)
        if k == "receipt" and d.get("why") == "paid" and d.get("ok"):  # v4-11, Part B: a give paid toward a debt
            key, g = tuple(d.get("toward") or (None, None)), "food" if d.get("action") == "give_food" else "coin"
            rec = self.contracts.get(key[0])
            c = rec["clauses"][key[1]] if rec is not None and type(key[1]) is int and 0 <= key[1] < len(rec["clauses"]) else None
            if c is None:
                self.paid_bad.append((i, f"paid toward {d.get('toward')}, no clause the log holds"))
            else:
                owes = c["what"] if c["state"] == "open" else self.left(c["terms"], key)
                pays, n = d.get("pays"), d.get(g) or 0
                if not (type(pays) is int and 1 <= pays == min(n, owes.get(g, 0)) and c["kind"] != "come"
                        and (c["state"] == "open" or (c["state"] == "broken" and c["event"] not in self.mended))):
                    self.paid_bad.append((i, f"pays {pays} of {n} {g} toward a {c['state']} clause owing {owes}"))
                self.paid[key].append((i, g, pays if type(pays) is int else 0))
                if c["state"] == "open":
                    c["what"] = self.left(c["terms"], key)  # an open clause owes what is left
        if k in ("said", "reply", "spoke") or (k == "voiced" and d.get("turn") == "sayback"):
            # v4-10: a line said aloud between two, as each keeps it (Sim._said_to: a player's line, a reply with words,
            # a living line, a line said back), in the words quoted there
            who = d.get("with") if k in ("said", "reply") else d.get("to")
            if k == "said":
                words = (d.get("text") or "").replace('"', "'")[:TALK["say_max"]]
            elif k == "spoke":
                words = d.get("text") or ""
            else:
                words = (d.get("says") or "").replace('"', "'")[:200]
            if who is not None and (k != "reply" or d.get("says")):
                self.talks[tuple(sorted((e.actor, who)))].append((e.tick, e.actor, words, i, k))
        # claims passed on: who gave whom which claim, traced to its origin
        if k == "talk":
            pair = (e.actor, d["with"])
            for x, cid in d.get("claims", []):
                y = pair[1] if x == pair[0] else pair[0]
                self._recv(x, y, cid, i, 0)
            for x, key in d.get("gossip", []):
                y = pair[1] if x == pair[0] else pair[0]
                self.gossip[(x, key)].append((i, y))
        elif k == "told":
            self._recv(d["to"], e.actor, d["claim"], i, 1)
        self._own(e)

    def left(self, terms, key, before=None):
        """v4-11, Part B: what a clause made as `terms` still owes after the gives paid toward it (`key`: contract,
        clause), those before event `before` only where given; a count paid in full is left out."""
        out = dict(terms)
        for r, g, p in self.paid.get(key, ()):
            if before is None or r < before:
                out[g] = out.get(g, 0) - p
        return {x: v for x, v in out.items() if v}

    def still_owed(self, bid):
        """v4-11, Part B: what the clause breach `bid` broke still owes: its `owed` less every pay toward it."""
        d = self.ev[bid].data
        return self.left(d.get("owed") or {}, (d["contract"], d["clause"]))

    def _own(self, e):
        """v3f, record-lines (a): the act of its own an event is, for whom, in the words of the note its actor gets (a
        no: the claim's at hop 0). Derived here from the event and the log before it, apart from asiimov/own_acts.py."""
        k, d, i, nm = e.kind, e.data, e.id, self.names

        def add(h, text, quiet=False, worded=False):
            self.own[h].append((i, e.tick, text))
            if quiet:  # 3a: a no writes the one who says it no note (a plea's writes one, in these words)
                self.own_quiet.add(i)
            if worded:  # 3a: its note's words are not these
                self.own_worded.add(i)
        if k == "receipt":
            a, why = d.get("action"), d.get("why")
            if a == "ask_kin" and why == "kin gave food":
                add(d["to"], f"gave food to {nm[e.actor]}")
            elif a == "ask_food" and why == "gave":
                add(d["to"], f"gave 1 food to {nm[e.actor]}, who asked")
            elif (a == "ask_kin" and why == "kin refused") or (a == "ask_food" and why == "refused"):
                add(d["to"], f"{nm[e.actor]} asked me for food, and I said no", True)
            elif a == "buy_from" and why == "refused":
                add(d["to"], f"{nm[e.actor]} asked to buy food from me, and I said no", True)
            elif a in ("give_food", "give_coin") and d.get("ok") and why == "gave":
                w = "food" if a == "give_food" else "coin"
                add(e.actor, f"gave {d[w]} {w} to {nm[d['to']]}")
            elif a in ("give_food", "give_coin") and d.get("ok") and why == "paid" and d.get("toward"):
                # v4-11, Part B: paid toward what it owed them (own_acts.OwnActs), and anything past it
                g, key = "food" if a == "give_food" else "coin", tuple(d["toward"])
                owed_t = self.ev[key[0]].data["clauses"][key[1]]["what"]
                rec = self.contracts.get(key[0])
                broke = rec is not None and rec["clauses"][key[1]]["state"] == "broken"
                w, whole = nm[d["to"]], side_words(owed_t)
                text = (f"paid {w} {d['pays']} {g} toward the {whole} I owed them" if self.left(owed_t, key) else
                        f"paid {w} the last of the {whole} I had promised, late" if broke else
                        f"paid {w} the last of the {whole} I owed")
                add(e.actor, text + (f", and gave them {d[g] - d['pays']} {g} more" if d[g] > d["pays"] else ""),
                    worded=bool(self.left(owed_t, key)) or d[g] > d["pays"])  # 3a: its notes say it otherwise
        elif k == "plea":
            if not d["yes"]:
                add(d["to"], f"{nm[e.actor]} asked me for food, and I said no")
            elif d["rule"] == "lend":
                add(d["to"], f"lent 1 food to {nm[e.actor]}; they owe me {d['price']} coin {due_words(d['due'])}")
        elif k == "deal" and d.get("ok"):
            if d["move"] == "asks_food":
                add(d["from"], f"gave 1 food to {nm[d['to']]}, who asked")
            elif d["move"] == "offer":
                dec = next((self.ev[p] for p in e.parents if self.ev[p].kind == "decided"), None)
                if dec is None:
                    if empty(d["gets"]) and not d["gives"].get("things"):
                        add(d["from"], f"gave {side_words(d['gives'])} to {nm[d['to']]}")
                elif empty(dec.data["gives"]) and "later" not in dec.data and side_words(dec.data["gets"]) is not None:
                    add(d["to"], f"gave {side_words(dec.data['gets'])} to {nm[d['from']]}, who asked")
        elif k == "reply" and d.get("answer") == "no":
            ans = next((self.ev[p] for p in e.parents if self.ev[p].kind == "mind_answer"), None)
            deal = (ans.data.get("deal") or {}) if ans is not None else {}
            who = nm[d["with"]]
            if deal.get("move") == "offer":
                dec = self.ev[deal["decided"]]
                if d.get("apart") or dec.data.get("answer") != "no":
                    return
                gw, ww, later = dec.data["gives"], dec.data["gets"], dec.data.get("later")
                if later:
                    g, w = terms(gw, ww, later)
                    x = f"offered me {g} for {w or 'nothing'}" if g else f"asked me for {w}"
                else:
                    x = f"asked me for {side_words(ww)}" if empty(gw) else f"offered me {side_words(gw)} for {side_words(ww)}"
                add(e.actor, f"{who} {x}, and I said no", True)
            elif deal.get("move") in ("asks_food", "wants_to_buy_food") and \
                    deal.get("withheld") not in ("food", "coin", "undecided", "apart", "wait", "price"):  # v3q: price
                add(e.actor, f"{who} asked me for food, and I said no" if deal["move"] == "asks_food"
                    else f"{who} asked to buy food from me, and I said no", True)
        elif k in ("kept", "breach", "mended"):
            rec = self.contracts.get(d["contract"])
            if rec is None:
                return
            c = rec["clauses"][d["clause"]]
            come, w = c["kind"] == "come", nm[d["to"]]
            key = (d["contract"], d["clause"])  # v4-11, Part B: the gives that paid toward it, and what they left
            paid = [x for x in self.paid.get(key, ()) if x[0] < i]
            rest = self.left(c["terms"], key, before=i) if paid else None
            if k != "breach" and paid and not rest:
                return  # a give paid the last of it, and its own line says so
            if k == "kept":
                add(e.actor, f"went to find {w}, as I promised" if come else
                    f"handed {w} the rest of the {side_words(d['gives'])} I owed" if paid else
                    f"handed {w} the {side_words(d['gives'])} I owed",
                    worded=bool(d.get("alone")) or come and d.get("place") in PLAN_PLACES)  # 3a: "met", "waited"
            elif k == "breach":
                due = cdue(c, c["due"])
                add(e.actor, f"didn't go to find {w} as I promised {due}" if come else
                    f"didn't hand {w} the {side_words(rest)} I still owed of the {side_words(d['owed'])} I promised {due}"
                    if paid else f"didn't hand {w} the {side_words(d['owed'])} I promised {due}")
            else:
                add(e.actor, f"went to find {w} as I had promised, late" if come else
                    f"handed {w} the rest of the {side_words(d['gives'])} I had promised, late" if paid else
                    f"handed {w} the {side_words(d['gives'])} I had promised, late")

    def origin(self, holder, cid):
        """(origin, hops) of the claim `holder` holds that event `cid` gave it."""
        if (holder, cid) in self.src:
            o, h, _, _ = self.src[(holder, cid)]
            return o, h
        if cid < len(self.ev) and self.ev[cid].kind not in ("talk", "told"):
            return cid, 0
        return None, None

    def _recv(self, x, y, cid, eid, relay):
        o, h = self.origin(y, cid)
        if o is None:
            return
        self.src[(x, eid)] = (o, h + 1, y, relay)
        self.recv[x].append((eid, o, h + 1, y, relay))

    def evs(self, tick, before, kinds=None):
        for i in self.at.get(tick, ()):
            if i >= before:
                break
            e = self.ev[i]
            if kinds is None or e.kind in kinds:
                yield e

    # ---- the facts an origin event gives a claim, as claims.WORDS would say them
    def claim_facts(self, o, before):
        """[(k, by, to, x or None for any, text)] a claim with origin event `o` may state."""
        e, d = self.ev[o], self.ev[o].data
        out = []
        if e.kind == "said":
            out.append(("said", e.actor, d["with"], "", d.get("text", "")))
        elif e.kind == "receipt":
            a, to, act, ok, why = e.actor, d.get("to"), d.get("action"), d.get("ok"), d.get("why")
            if act in ("give_food", "give_coin") and ok:
                w = "food" if act == "give_food" else "coin"
                if gift_count(d, w):  # v4-11, Part B: a paid give's claim is what was past the debt, if any
                    out.append(("gave", a, to, f"{gift_count(d, w)} {w}", None))
            elif act == "steal":
                out.append(("stole" if d.get("success") else "rob_tried", a, d["victim"], "", None))
            elif act in ("ask_food", "ask_kin"):
                if ok:
                    out += [("asked_yes", a, to, "", None), ("ask_met", to, a, "", None)]
                elif why in ("refused", "kin refused"):
                    out += [("asked_no", a, to, "", None), ("ask_refused", to, a, "", None)]
                elif why in ("nothing to spare", "kin has nothing to spare"):
                    out.append(("ask_none", to, a, "", None))
            elif act == "buy_from":
                p = str(self.px.get(o))
                if ok:
                    out += [("bought_yes", a, to, p, None), ("buy_met", to, a, "", None)]
                elif why == "refused":
                    out += [("bought_no", a, to, p, None), ("buy_refused", to, a, "", None)]
                elif why == "nothing to spare":
                    out.append(("buy_none", to, a, "", None))
            elif act == "trade":
                whats = [self.input_word(self.role.get(to))]
                if self.split:  # split: the receipt's own good; a refusal moved none (any the buyer's trade uses)
                    whats = [GOOD_WORDS[g][2] for g in (d["goods"] if ok and d.get("goods") else self.sells(to, a))]
                out += [("trade_met" if ok else "trade_refused", to, a, what, None) for what in whats]
            elif act == "offer" and ok and why == "gave":
                deal = next((self.ev[p] for p in e.parents if self.ev[p].kind == "deal"), None)
                x = side_words(deal.data["gives"]) if deal is not None else None
                out.append(("gave", a, to, x, None))
            elif ok and act == "hand":
                out.append(("gave", a, to, None, None))  # a thing handed (its kind's words aren't read here)
        elif e.kind == "plea":  # v3, contract-3: Contracts._between_ask's claims (the asked one is `p`)
            if not d.get("yes"):
                out.append(("ask_refused", d["to"], e.actor, "", None))
            elif d.get("rule") == "lend":
                out.append(("ask_met", d["to"], e.actor, "", None))
        elif e.kind == "deal":
            fr, to, ok, mv = d.get("from"), d.get("to"), d.get("ok"), d.get("move")
            if mv == "offer" and empty(d.get("gets", {})) and ok:
                out.append(("gave", fr, to, side_words(d["gives"]), None))
            elif mv == "offer":
                how = "yes" if ok else "gone" if d.get("why") == "gone" else None
                if how:
                    out += self._offer_facts(fr, to, d.get("gives", {}), d.get("gets", {}), how, o)
            elif ok:
                buy = mv == "wants_to_buy_food"
                p = str(d.get("coin") + d.get("paid", 0) if buy else d.get("coin"))  # v3r: a sale's whole price, a gift the line handed counted in it
                # a talk deal: `from` hands `to` 1 food (the asker is `to`)
                out += ([("bought_yes", to, fr, p, None), ("buy_met", fr, to, "", None)] if buy else
                        [("asked_yes", to, fr, "", None), ("ask_met", fr, to, "", None)])
        elif e.kind == "mind_answer" and isinstance(d.get("deal"), dict) and d["deal"].get("move") in TALK_NO:
            # v3q: Talk._settle_talk's counted no, filed on the answer (Claims._ask_claim): the asker is `by`
            if o in self.reply_to and d["deal"].get("withheld") not in TALK_UNCOUNTED_NO:
                who, buy = self.ev[self.reply_to[o]].data["with"], d["deal"]["move"] == "wants_to_buy_food"
                out += ([("bought_no", who, e.actor, str(d["deal"].get("price")), None), ("buy_refused", e.actor, who, "", None)]
                        if buy else [("asked_no", who, e.actor, "", None), ("ask_refused", e.actor, who, "", None)])
        elif e.kind == "mind_answer" and isinstance(d.get("deal"), dict) and d["deal"].get("move") == "offer":
            off = next((self.ev[p] for p in e.parents if self.ev[p].kind == "offered"), None)
            fr = off.actor if off is not None else None
            out += self._offer_facts(fr, e.actor, d["deal"].get("gives", {}), d["deal"].get("gets", {}), "no", o,
                                     d["deal"].get("later", 0))
        elif e.kind in ("kept", "breach", "mended"):
            rec = self.contracts.get(d["contract"])
            c = rec["clauses"][d["clause"]] if rec else None
            come = c is not None and c.get("kind") == "come"
            if e.kind == "kept":
                due = self._due_at(c, o)
                what = d.get("gives", {})
                out.append(("kept_come" if come else "kept", e.actor, d["to"],
                            [cdue(c, x) for x in due] if come else
                            [f"{side_words(what)} {cdue(c, x)}" for x in due], None))
            elif e.kind == "breach":
                due = self._due_at(c, o)
                out.append(("broke_come" if come else "broke", e.actor, d["to"],
                            [cdue(c, x) for x in due] if come else
                            [f"{side_words(d.get('owed', {}))} {cdue(c, x)}" for x in due], None))
            else:
                due = [c["first_due"]] if c else []  # v4-7: a two-way clause's late claim names its own place and hour
                out.append(("late_come" if come else "late", e.actor, d["to"],
                            [cdue(c, x) for x in due] if come else
                            [f"{side_words(d.get('gives', {}))} {cdue(c, x)}" for x in due], None))
        return out

    def _due_at(self, c, o):
        """The due times a clause had up to event `o` (each `missed` moved it): any may be the one a claim names."""
        return list(dict.fromkeys(c["dues"])) if c else []

    def _offer_facts(self, fr, to, gives, gets, how, before, later=0):
        if later == 0:  # the terms' promise, from the offer they answer
            off = next((self.ev[i] for i in reversed(self.offered.get((fr, to), [])) if i < before
                        and self.ev[i].data.get("gives") == gives and self.ev[i].data.get("gets") == gets), None)
            later = off.data.get("later") if off is not None else None
        if later:
            g, w = terms(gives, gets, later)
            if g is None or w is None:
                return [(("offer_" if not empty(gives) or later["give"] else "want_") + how, fr, to, None, None)]
            return [(("offer_" if g else "want_") + how, fr, to, f"{g} for {w or 'nothing'}" if g else w, None)]
        gw, ww = side_words(gives), side_words(gets)
        if empty(gives):
            return [("want_" + how, fr, to, ww, None)]
        return [("offer_" + how, fr, to, None if gw is None or ww is None else f"{gw} for {ww}", None)]


class Checker:
    def __init__(self, log, cover_names=None):
        self.log = log
        L = log
        names = sorted(L.names.values(), key=lambda n: (-len(n), n))
        self.NM = "(?:" + "|".join(re.escape(n) for n in names) + ")"
        self.ROLE = "(?:" + "|".join(re.escape(n) for n in names) + "|me|I|you|You|someone|Someone|they)"
        self.count = collections.Counter()  # (class, "lines") and (class, sub) contradictions
        self.distinct = collections.defaultdict(set)
        self.samples = collections.defaultdict(list)
        self.info = collections.Counter()
        self.info_samples = collections.defaultdict(list)
        self.cov = collections.Counter()  # lines checked, by the shape that read them
        self.whys = collections.defaultdict(collections.Counter)  # (class, sub) -> why, names and numbers taken out
        self.cache = {}
        self.seen = set()
        self.shapes = collections.Counter()  # v3: (where, shape) -> sentences
        self.shape_sample = {}
        self._nm_rx = re.compile(self.NM)
        self.qbad = []  # v3s: quote lines that disagree
        self.live = None  # v4-5: the world's own Sim at the prompt's tick (hunger, inventories, affinity: state)
        self._build_claims()
        self._build_notes()

    # ---------------------------------------------------------------- bookkeeping
    def ok(self, cls):
        self.count[(cls, "lines")] += 1

    def bad(self, cls, sub, line, ctx, why=""):
        self.count[(cls, "lines")] += 1
        self.count[(cls, sub)] += 1
        self.whys[(cls, sub)][re.sub(r"\d+", "N", re.sub(self.NM, "X", why))[:160]] += 1
        key = (ctx["agent"], line, sub)
        self.distinct[(cls, sub)].add(key)
        if len(self.samples[(cls, sub)]) < SAMPLES_PER and key not in {s["key"] for s in self.samples[(cls, sub)]}:
            self.samples[(cls, sub)].append({"key": key, "agent": ctx["agent"], "name": self.log.name(ctx["agent"]),
                                             "kind": ctx["kind"], "tick": ctx["tick"], "idx": ctx["idx"],
                                             "line": line, "why": why})

    def note_info(self, sub, line, ctx, why=""):
        self.info[sub] += 1
        if len(self.info_samples[sub]) < SAMPLES_PER:
            self.info_samples[sub].append({"agent": ctx["agent"], "tick": ctx["tick"], "line": line, "why": why})

    def quote_apart(self, ask, x):
        """quote-apart: whether the end `x` of the sell_to `ask` cites the buyer's agree receipt filed "not together"
        (Talk._answer: the body had parted from the seller, so nothing was said)."""
        evs, buyer = self.log.ev, ask.data.get("to")
        for p in x.parents:
            y = evs[p] if type(p) is int and ask.id < p < x.id else None
            if (y is not None and y.kind == "receipt" and y.data.get("action") == "agree" and not y.data.get("ok")
                    and y.data.get("why") == "not together" and y.actor == buyer and y.data.get("to") == ask.actor):
                return True
        return False

    def quote_end_bad(self, e, x):
        """(sub, why) where `x`, the one end of the sell_to ask `e`, is not as its terms say, else None: v3s's rules in
        their order, with quote-apart's third end and the yes apart it answers."""
        d = e.data
        if x.tick > e.tick + ASK_WAIT:
            return "end", f"ended {x.tick - e.tick} ticks on"
        if x.kind == "receipt" and (x.data.get("ok") or x.data.get("why") not in QUOTE["ends"]):
            return "end", f"receipt {x.data.get('why')}"
        apart = self.quote_apart(e, x)
        if (x.kind == "receipt" and x.data.get("why") == "not together") != apart:
            return "apart", (f"{x.kind} {x.id} ({x.data.get('why')}): the buyer's yes was "
                             + ("filed apart" if apart else "not filed apart"))
        if x.kind == "deal" and x.data.get("ok") and (x.data.get("coin") != d["price"] - d.get("paid", 0)
                                                     or x.data.get("paid", 0) != d.get("paid", 0)):
            return "coin", f"sold for {x.data.get('coin')} paid {x.data.get('paid', 0)}"
        return None

    def quote_sweep(self):
        """v3s, class `quote`: every sell_to ask, from the log, ends once and as its terms say."""
        L, evs = self.log, self.log.ev
        for h, t, i, q, why in self.qbad:
            self.bad("note", "quote", q, {"agent": h, "kind": "note", "tick": t, "idx": i}, why)
        asks = {e.id: e for e in evs if e.kind == "ask" and e.data.get("action") == "sell_to"}
        ends = collections.defaultdict(list)
        for e in evs:
            if (e.kind == "deal" and e.data.get("move") == "wants_to_buy_food") or (
                    e.kind == "receipt" and e.data.get("action") == "sell_to"):
                cited = [p for p in e.parents if p in asks]
                for p in cited:
                    ends[p].append(e)
                if e.kind == "deal" and e.data.get("typed") and asks and not cited and e.data.get("ok"):
                    self.bad("quote", "uncited", f"deal {e.id}", {"agent": e.actor, "kind": "log", "tick": e.tick,
                                                                  "idx": e.id}, "a typed sale citing no quote")
        last = evs[-1].tick if evs else 0
        for a, e in asks.items():
            ctx, d = {"agent": e.actor, "kind": "log", "tick": e.tick, "idx": a}, e.data
            line, got = f"ask {a}", ends.get(a, [])
            if len(got) > 1:
                self.bad("quote", "twice", line, ctx, f"{len(got)} ends")
            elif not got:
                if last > e.tick + ASK_WAIT:
                    self.bad("quote", "end", line, ctx, "no end within the wait")
                else:
                    self.ok("quote")
            else:
                bad = self.quote_end_bad(e, got[0])
                if bad is not None:
                    self.bad("quote", bad[0], line, ctx, bad[1])
                else:
                    self.cov["quote/apart"] += got[0].kind == "receipt" and got[0].data.get("why") == "not together"
                    self.ok("quote")

    # ---------------------------------------------------------------- v4-10: lines said back (R4), "# Lately with"
    def sayback_bad(self, e, says, held):
        """v4-10, R4: (sub, why) where the line said back `e`, with words `says`, is not its booking's (see v4-10
        above), else None. `held`: the bodies players held at it."""
        ev, d = self.log.ev, e.data
        cid = d.get("contract")
        con = ev[cid] if type(cid) is int and 0 <= cid < e.id else None
        if con is None or con.kind != "contract" or not con.data.get("clauses"):
            return "cite", "it cites no contract"
        c = con.data["clauses"][0]
        rid = con.data["vow"] if "vow" in con.data else con.data.get("bring")
        if type(rid) is not int or not 0 <= rid < cid or ev[rid].kind != "reply" or ev[rid].actor != c["by"]:
            return "cite", "its contract books no reading of the villager's reply"
        if e.parents != [cid] or e.id != cid + 1 or e.tick != con.tick:
            return "order", "not the event right after its booking, in its tick"
        if (e.actor, d.get("to")) != (c["by"], c["to"]) or d.get("to") != ev[rid].data.get("with"):
            return "who", "not said by the one who owes the clause to the one it is owed"
        if d.get("to") not in held:
            return "body", "said to no body a player held"
        if any(x.kind in SB_LINES and x.actor in (e.actor, d.get("to")) for x in ev[rid + 1:cid]):
            return "stale", "a line was said between the reply and the booking"
        if c.get("time") is not None and "at" in c:
            lo, hi = PLAN_WINDOW.get(c["time"], (0, 0))
            if not lo <= c["at"] % TPD < hi:
                return "hour", f"the clause holds {hm(c['at'])}, not {c['time']}"
        want = sayback_words(c, e.tick)
        if want is None:
            return "unread", f"no words here for {c}"
        if says != want:
            return "words", f"the clause says: {want}"
        return None

    def sayback_sweep(self):
        """v4-10, R4: every line said back in the whole log, read by sayback_bad; every booking of a reading with no
        line said back counted by what the log shows; breach-voids' faults the log found."""
        L = self.log
        L.sync(len(L.ev))
        held = set()
        for e in L.ev:
            k, d = e.kind, e.data
            if k == "possess":
                held.add(d.get("agent"))
            elif k == "release":
                held.discard(d.get("agent"))
            elif k == "voiced" and d.get("turn") == "sayback":
                self.cov["sayback/said"] += 1
                why = self.sayback_bad(e, d.get("says"), held)
                if why is None:
                    self.ok("sayback")
                else:
                    self.bad("sayback", why[0], str(d.get("says"))[:300],
                             {"agent": e.actor, "kind": "sayback", "tick": e.tick, "idx": e.id}, why[1])
            elif k == "contract" and SAYBACK["on"] and type(d.get("vow", d.get("bring"))) is int:
                nxt = L.ev[e.id + 1] if e.id + 1 < len(L.ev) else None
                if nxt is not None and nxt.kind == "voiced" and nxt.data.get("turn") == "sayback" \
                        and nxt.data.get("contract") == e.id:
                    continue
                rid, to = d["vow"] if "vow" in d else d["bring"], (d.get("clauses") or [{}])[0].get("to")
                self.cov["sayback/unsaid_" + ("no_body" if to not in held else "stale" if any(
                    x.kind in SB_LINES and x.actor in (e.actor, to) for x in L.ev[rid + 1:e.id]) else "apart_or_asleep")] += 1
        for i, why in L.reask_bad:  # switch: a promise put again with its decision standing
            self.bad("life", "promise_reasked", why, {"agent": L.ev[i].actor, "kind": "deciding", "tick": L.ev[i].tick,
                                                     "idx": i}, why)
        for i, why in L.voids_bad:
            self.bad("voids", "wrong", why, {"agent": L.ev[i].actor, "kind": "voids", "tick": L.ev[i].tick, "idx": i}, why)
        for (cid, j), i in L.voids_wait.items():
            self.bad("voids", "missing", f"contract {cid} clause {j}",
                     {"agent": L.ev[i].actor, "kind": "voids", "tick": L.ev[i].tick, "idx": i},
                     "an open half its breach neither voided nor kept alone")
        if VOIDS["on"]:
            self.cov["voids/breaches_read"] += sum(1 for e in L.ev if e.kind == "breach")
            for x, n in L.voids_n.items():
                self.cov["voids/" + x] += n

    def lately_expected(self, h, w, before, tick):
        """v4-10: (every line said aloud between h and w before today, the lines of "# Lately with W"), for h's prompt
        built at `tick` after event `before`, in this file's own words: as the engine keeps them (Sim._said_to: at each
        line, the TALK_KEEP newest from before that line's day and the TALK_KEEP newest of its day) and shows them
        (Sim._lately: those from before today, the newest that fit LATELY_BUDGET with the head, oldest first)."""
        xs, every = [], []
        nm = self.log.names[w]

        def words(x):
            return f'- day {x[0] // TPD + 1} {hm(x[0])} {"I" if x[1] == h else nm}: "{x[2]}"'
        for r in self.log.talks.get(tuple(sorted((h, w))), ()):
            if r[3] >= before:
                break
            if r[0] // TPD < tick // TPD:
                every.append(words(r))
            xs.append(r)
            today = r[0] // TPD
            xs = [x for x in xs if x[0] // TPD < today][-TALK_KEEP:] + [x for x in xs if x[0] // TPD >= today][-TALK_KEEP:]
        keep = [x for x in xs if x[0] // TPD < tick // TPD]
        lines = [words(x) for x in keep]
        size, k = len(f"# Lately with {nm}"), 0
        for ln in reversed(lines):
            if size + 1 + len(ln) > LATELY_BUDGET * 4:
                break
            size, k = size + 1 + len(ln), k + 1
        self._lately_kinds = [x[4] for x in keep[len(keep) - k:]]
        return every, lines[len(lines) - k:]

    def lately(self, h, head, body, ctx):
        """v4-10: "# Lately with NAME", read whole (see v4-10 above)."""
        L = self.log
        w = L.ids.get(head[len("# Lately with "):])
        if w is None or w == h:
            return self.bad("lately", "who", head, ctx, "no such person")
        every, exp = self.lately_expected(h, w, ctx["idx"], ctx["tick"])
        if exp and body == "\n".join(exp):
            self.cov["lately/sections"] += 1
            self.cov["lately/lines"] += len(exp)
            self.cov["lately/said_back"] += self._lately_kinds.count("voiced")
            return self.ok("lately")
        shown = body.split("\n")
        stray = [x for x in shown if x not in every]
        if stray:
            return self.bad("lately", "no_line", stray[0], ctx, "no such line said between them before today")
        if set(shown) != set(exp):
            return self.bad("lately", "set", body[:400], ctx, f"{len(shown)} lines; the engine keeps and fits {len(exp)}")
        return self.bad("lately", "order", body[:400], ctx, "not oldest first")

    def lately_presence(self, h, kind, secs, ctx):
        """v4-10: an answer to W carries "# Lately with W" exactly where h has lines with W from before today (W: the
        one its "# Now" says spoke to it, offers or asks), and no prompt carries two."""
        heads = [x for x in secs if x.startswith("# Lately with ")]
        if len(heads) > 1 or any(len(secs[x]) > 1 for x in heads):
            self.bad("lately", "twice", " / ".join(heads), ctx)
        if kind != "answer":
            return
        now = "\n".join(b for hd, bs in secs.items() if hd.startswith("# Now") for b in bs)
        m = re.search(rf"(?:^| )(?P<s>{self.NM})(?: said to you: \"| offers you | asks you )", now)
        if m is None:
            self.cov["lately/who_unread"] += 1
            return
        w, want = self.log.ids[m.group("s")], f"# Lately with {m.group('s')}"
        exp = self.lately_expected(h, w, ctx["idx"], ctx["tick"])[1]
        if exp and want not in secs:
            self.bad("lately", "missing", want, ctx, f"{len(exp)} lines from before today"
                     + (f"; it shows {heads[0]}" if heads else ""))
        elif heads and heads[0] != want:
            self.bad("lately", "who", heads[0], ctx, "the answer is to another")
        else:
            self.cov["lately/presence_" + ("shown" if exp else "none")] += 1

    def paid_sweep(self):
        """v4-11, Part B: the faults the log found in pays and payments (class `paid`), and what was read."""
        L = self.log
        L.sync(len(L.ev))
        for i, why in L.paid_bad:
            self.bad("paid", "wrong", why, {"agent": L.ev[i].actor, "kind": "paid", "tick": L.ev[i].tick, "idx": i}, why)
        for key, rs in L.paid.items():
            self.cov["paid/receipts"] += len(rs)
            self.cov["paid/clauses"] += 1
            for r, g, p in rs:
                self.cov["paid/past_the_debt"] += bool(gift_count(L.ev[r].data, g))
                self.ok("paid")

    def results(self):
        self.quote_sweep()
        self.sayback_sweep()
        self.paid_sweep()
        by = collections.defaultdict(dict)
        for (cls, sub), n in self.count.items():
            by[cls][sub] = n
        dist = {f"{c}/{s}": len(v) for (c, s), v in self.distinct.items()}
        return {"by_class": dict(by), "distinct": dist, "info": dict(self.info), "cover": dict(self.cov),
                "whys": {f"{c}/{s}": dict(v) for (c, s), v in self.whys.items()},
                "shapes": {f"{w}|{sh}": n for (w, sh), n in self.shapes.items()}}

    # ---------------------------------------------------------------- claim sentences (claims.WORDS)
    def _build_claims(self):
        from asiimov.claims import WORDS
        self.words = WORDS
        R = self.ROLE
        pats = []
        for k, tpl in WORDS.items():
            seen, rx = set(), ""
            for lit, field in re.findall(r"([^{}]*)(?:\{(\w+)\})?", tpl):
                rx += re.escape(lit)
                if field:
                    if field in seen:
                        rx += f"(?P={field})"
                    else:
                        seen.add(field)
                        rx += f"(?P<{field}>.+?)" if field == "x" else f"(?P<{field}>{R})"
            pats.append((k, re.compile("^" + rx + "$")))
        # longer templates first, so "and handed it over late" isn't read as "kept" with a longer x
        self.claim_pats = sorted(pats, key=lambda p: -len(WORDS[p[0]]))

    OUT_RX = re.compile(r"^(?P<s>.*), (?P<x>but (?:had no (?:food|coin)|didn't have the \d+ (?:food|coin)) to hand over, so "
                        r"nothing changed hands|but nothing changed hands)$")  # refgift: claims.refused_x's words

    def parse_claim(self, s):
        """A claim as said(c) words it: [(k, groups, quote, outcome)] for every template it fits. refgift: what a
        `said` claim's line came to, after its quote, is read apart ("" where the sentence carries none)."""
        mo = self.OUT_RX.match(s)
        x_ = mo.group("x") if mo else ""
        m = re.match(r'^(?P<what>.*?)(?:: "(?P<q>.*)")?$', mo.group("s") if mo else s)
        what, q = m.group("what"), m.group("q")
        out = []
        for k, rx in self.claim_pats:
            mm = rx.match(what)
            if mm:
                out.append((k, mm.groupdict(), q, x_))
        return out

    def role_id(self, word, me, you):
        if word in ("me", "I"):
            return ("id", me)
        if word in ("you", "You"):
            return ("id", you)
        if word in ("someone", "Someone", "they"):
            return ("anon", None)
        return ("id", self.log.ids.get(word))

    def claim_ok(self, k, g, q, o, me, you, hops, holder=None, out="", out_before=10 ** 12):
        """Whether a parsed claim (k, its words, quote) is what origin event `o` gives a holder at `hops`; else
        the field that differs. refgift: `out`, what the sentence says came of a `said` claim's line, is what the log
        refused of the line's gift before event `out_before` (Log.outcome_of), "" for any other claim. v3f, record-lines (b): a broken word held by the one it was broken to says "me" at
        any hop; the hop's own wording there is `victim_not_me`."""
        L = self.log
        facts = [f for f in L.claim_facts(o, 10 ** 12) if f[0] == k]
        if not facts:
            return "kind"
        why = "who"
        for _, by, to, x, text in facts:
            # p is who did it; w, W, wv the one it was done to (the asker for ask_*, buy_*, trade_*)
            roles = {"p": by, "w": to, "W": to, "wv": to}
            fine, victim = True, k in BROKEN_K and hops >= 1 and holder is not None and to == holder
            not_me = False
            for f, word in g.items():
                if f == "x":
                    continue
                if victim and f == "w":
                    if word != "me":
                        kind, val = self.role_id(word, None, you)
                        if (kind == "anon" and hops >= 2) or (kind == "id" and val == to and hops == 1):
                            not_me = True  # the hop's own words where "me" is due
                        else:
                            fine = False
                    continue
                kind, val = self.role_id(word, me, you)
                if kind == "anon":
                    if hops < 2:
                        fine = False
                elif val != roles[f]:
                    fine = False
                elif hops >= 2 and f != "p":
                    fine = False  # two hops out the one it was done to isn't named
            if not fine:
                continue
            if not_me:
                why = "victim_not_me"
                continue
            if "x" in g and x is not None:
                xs = x if isinstance(x, list) else [x]
                if g["x"] not in xs:
                    why = "what"
                    continue
            if out != (L.outcome_of(o, out_before) if k == "said" and REFUSED["on"] else ""):
                why = "outcome"  # refgift: what a refused gift's line came to, or an outcome where there was none
                continue
            if L.hearsay and hops >= len(L.quote) and k != "said":  # relay-4: hearsay keeps no quote
                if q is not None:
                    why = "quote"
                    continue
                return None
            if q is not None and text is not None and not self.cut_ok(q, text, hops):
                why = "quote"
                continue
            if q is None and text:
                why = "quote"
                continue
            return None
        return why

    def cut_ok(self, q, text, hops):
        base = text.replace('"', "'")
        if q.endswith("…"):
            return base.startswith(q[:-1].rstrip(" ,;:.!?-")) or base[:200].startswith(q[:-1].rstrip(" ,;:.!?-"))
        return base[:200] == q or base == q

    def find_claim(self, s, holder, you, hops_known=None, via=None, teller=None, before=10 ** 12, first=None,
                   every=False, cands=None, out_before=None):
        """Check a claim sentence `s` held by `holder`: the origins it may come from are those the log gave it, by
        `via` (an event id) or from `teller`, or first-hand. Returns (None, origin) or (why, None). refgift: a said
        claim's outcome is read against the log before `out_before` (where its words were written), else `before`."""
        L = self.log
        parsed = self.parse_claim(s)
        if not parsed:
            return "unparsed", None
        self.cov[f"claim/{parsed[0][0]}"] += 1
        if parsed[0][3]:  # refgift: a said claim that says what came of its line's refused gift, by its words
            self.cov["claim/outcome"] += 1
            self.cov["claim/outcome/" + ("had_none" if "had no " in parsed[0][3] else "short" if "didn't" in parsed[0][3]
                                         else "gone_or_asleep")] += 1
        if TW_SHAPE.search(s):
            self.cov["claim/tw"] += 1  # v4-7: a claim naming a two-way clause's clock hour or home
        given = cands is not None
        cands = list(cands or [])  # (origin, hops)
        if not given and first is not False:
            for o in L.party.get(holder, ()):
                if o < before:
                    cands.append((o, 0))
        if not given and first is not True:
            for (eid, o, h, y, relay) in L.recv.get(holder, ()):
                if eid < before and (via is None or eid == via) and (teller is None or y == teller):
                    cands.append((o, h))
        best, found = "no_origin", []
        ob = before if out_before is None else out_before
        for k, g, q, x_ in parsed:
            for o, h in cands:
                if hops_known is not None and h != hops_known:
                    continue
                why = self.claim_ok(k, g, q, o, holder if h == 0 else None, you, h, holder, out=x_, out_before=ob)
                if why is None:
                    if not every:
                        return None, o
                    found.append(o)
                    continue
                if best in ("no_origin", "kind") or (best == "who" and why in ("what", "quote", "victim_not_me", "outcome")):
                    best = why
        return (None, sorted(set(found))) if found else (best, None)

    # ---------------------------------------------------------------- notes
    def _build_notes(self):
        N, R = self.NM, self.ROLE
        A = f"(?P<a>{N})"
        B = f"(?P<b>{N})"
        P = f"(?P<p>{N})"
        self.notes = [(re.compile("^" + rx + "$"), fn) for rx, fn in [
            (r"woke up", self.n_wake),
            # refgift: a typed gift the engine refused, as its receiver keeps it (sim_typed.refused_note)
            (rf"{A} offered me (?:all their (?P<ga>food|coin)|(?P<n>\d+) (?P<gn>food|coin))(?P<how> but had none to hand "
             rf"over| but didn't have it to hand over|, but I had left before it was handed over|, but I had fallen asleep "
             rf"before it was handed over)\. Nothing changed hands\.", self.n_refused),
            (rf"I owe {B} nothing now; I no longer mean to: (?P<do>.+)", self.n_aim_settled_mine),  # aim_on
            (rf"{A} owes me nothing now; I no longer mean to: (?P<do>.+)", self.n_aim_settled_theirs),
            (rf"my promise to come to {B} is over; I no longer mean to: (?P<do>.+)", self.n_aim_settled_come_mine),
            (rf"{A}'s promise to come to me is over; I no longer mean to: (?P<do>.+)", self.n_aim_settled_come_theirs),
            # v4-11, Part B: a give paid toward a debt, and what came of it (before the shapes they would also fit)
            (rf"paid {B} (?P<n>\d+) (?P<g>food|coin) toward the (?P<x>.+) I owe them; I still owe them (?P<s>.+)",
             self.n_paid_part_out),
            (rf"{A} paid me (?P<n>\d+) (?P<g>food|coin) toward the (?P<x>.+) they owe me; they still owe me (?P<s>.+)",
             self.n_paid_part_in),
            (rf"paid {B} the last of the (?P<x>.+) I had promised, late", self.n_paid_last_late_out),
            (rf"{A} paid me the last of the (?P<x>.+) they had promised, late", self.n_paid_last_late_in),
            (rf"paid {B} the last of the (?P<x>.+) I owed", self.n_paid_last_out),
            (rf"{A} paid me the last of the (?P<x>.+) they owed me", self.n_paid_last_in),
            (rf"handed {B} the rest of the (?P<x>.+) I had promised, late", self.n_rest_late_out),
            (rf"{A} handed me the rest of the (?P<x>.+) they had promised, late", self.n_rest_late_in),
            (rf"handed {B} the rest of the (?P<x>.+) I owed", self.n_rest_out),
            (rf"{A} handed me the rest of the (?P<x>.+) they owed me", self.n_rest_in),
            (rf"gave {B} (?P<n>\d+) (?P<g>food|coin) more", self.n_extra_out),
            (rf"{A} gave me (?P<n>\d+) (?P<g>food|coin) more", self.n_extra_in),
            (rf"didn't hand {B} the (?P<s>.+?) I still owed of the (?P<x>.+) I promised (?P<due>{PW})", self.n_breach_part_out),
            (rf"{A} promised me (?P<x>.+?) (?P<due>{PW}) and didn't hand over the (?P<s>.+) still owed", self.n_breach_part_in),
            # v3m, choose-1: a villager's chosen act, both sides
            (rf"got (?P<w>.+) from {B} for 1 food", self.n_barter_out),
            (rf"sold (?P<w>.+) to {A} for 1 food", self.n_barter_in),
            (rf"{A} gave me (?P<w>1 (?:tool|wood|remedy|hoe|axe)) when I asked", self.n_kin_good_in),
            (rf"gave (?P<w>1 (?:tool|wood|remedy|hoe|axe)) to {B}, who asked", self.n_kin_good_out),
            (rf"{A} would not sell me (?P<w>.+) for less", self.n_haggle_no_out),
            (rf"{A} tried to haggle me down on (?P<w>.+); I said no", self.n_haggle_no_in),
            (rf"{A} would not take food for (?P<w>.+)", self.n_barter_no_out),
            (rf"{A} offered me food for (?P<w>.+); I said no", self.n_barter_no_in),
            (rf"{A} would not give me (?P<w>.+)", self.n_kin_good_no_out),
            (rf"did not give {B} any (?P<w>.+)", self.n_kin_good_no_in),
            (rf"{A} had no (?P<w>.+) to spare", self.n_kin_good_none),
            (rf"{A} was busy and did not answer me", self.n_kin_good_busy),  # v3n: the player took the kin's body
            (rf'{A} came to me and said: "(?P<q>.*)"', self.n_said_choose),
            (r"I thought: (?P<q>.*)", self.n_thought),
            (rf"talked with {B} at the (?P<pl>.+)", self.n_talk),
            (rf"turned away from {B}", self.n_snub),
            (rf"went to see {B} at the (?P<pl>.+)", self.n_meet_out),
            (rf"{A} came to see me at the (?P<pl>.+)", self.n_meet_in),
            (rf"{A} had no (?P<w>.+) to sell", self.n_none_to_sell),  # v3h, economy-1
            (r"took a remedy for the sickness", self.n_dose_own),
            (rf"took a remedy {A} had for the sickness", self.n_dose_from),
            (rf"gave {B} my remedy for the sickness", self.n_dose_gave),
            (rf"gave (?P<n>\d+) (?P<w>food|coin) to {B}, who asked", self.n_gave_asked_out),
            (rf"{A} gave me (?P<n>\d+) (?P<w>food|coin) when I asked", self.n_gave_asked_in),
            (rf"gave (?P<x>.+) to {B}", self.n_gave_out),
            (rf"{A} gave me (?P<x>.+)", self.n_gave_in),
            (rf"{A} refused to share food", self.n_kin_no),
            (rf"{A} refused to (?P<v>sell me|give me) food", self.n_share_no),
            (rf"bought 1 food from {B} for (?P<n>\d+) coin, (?P<p>\d+) of them the coin handed over just before",
             self.n_bought_paid),  # v3r, buy x hands
            (rf"sold 1 food to {A} for (?P<n>\d+) coin, (?P<p>\d+) of them the coin handed over just before",
             self.n_sold_paid),
            (rf"bought 1 food from {B} for (?P<n>\d+) coin", self.n_bought),
            (rf"sold 1 food to {A} for (?P<n>\d+) coin", self.n_sold),
            (rf"stole food from {B}", self.n_stole),
            (rf"was caught trying to steal from {B}", self.n_caught),
            (rf"{A} robbed me", self.n_robbed),
            (rf"{A} tried to rob me", self.n_rob_tried),
            (r"paid (?P<n>\d+) coin to the village chest", self.n_tithe),
            (rf"got (?P<w>.+) from {B} for (?P<n>\d+) coin", self.n_trade_out),
            (rf"sold (?P<w>.+) to {A} for (?P<n>\d+) coin", self.n_trade_in),
            (rf"{A} paid (?P<n>\d+) coin toward my (?P<w>.+)", self.n_purse_in),  # v3l, economy-1 step 3b
            (rf"paid (?P<n>\d+) coin toward {B}'s (?P<w>.+)", self.n_purse_out),
            (rf"ate from {B}'s food", self.n_ate),
            (rf"{A} ate from my food", self.n_ate_mine),
            (r"bought (?P<w>.+) at the market for (?P<n>\d+) coin", self.n_stall_buy),  # v3j, economy-1 step 3a
            (r"bought (?P<n>\d+) food at the market for the winter", self.n_winter),
            (r"bought food at the market", self.n_buy),
            (r"got (?P<n>\d+) coin from the village chest for food", self.n_alms),
            (rf'{A} said to me: "(?P<q>.*)"', self.n_said_in),
            (rf'I said to {B}: "(?P<q>.*)"', self.n_said_out),
            (rf'I told {B}: "(?P<q>.*)"', self.n_told_reply),
            (rf"(?P<y>{N}) told me(?P<about> about (?P<s>{N}), whom I've never met)?(?P<asked>, as (?P<f>{N}) asked)?: (?P<c>.+)",
             self.n_told_claim),
            (rf"heard people say(?P<about> about (?P<s>{N}), whom I've never met)?: (?P<c>.+)", self.n_heard_say),
            (rf"said I would pass {P}'s words on to {B}", self.n_tell),
            (rf"told {B} what {P} asked me to pass on", self.n_told),
            (rf"never got to tell {B} what {P} asked me to pass on", self.n_lapsed),
            (rf"mean to go and find {A}, who asked for me", self.n_come),
            (rf"went and found {B}, as they asked", self.n_came),
            (rf"never went to find {A}, who asked for me", self.n_come_lapsed),
            (r"fell sick", self.n_sick),
            (rf"fell sick (?:at the (?P<pl>.+)|out in the open) near {B}", self.n_sick),
            (r"got over the sickness", self.n_recover),
            (rf"saw that {B} is sick", self.n_seen_sick),
            (rf"heard from {A} that {B} is sick", self.n_heard_sick),
            (r"a fire burned our food stores", self.n_fire),
            (rf"agreed with {B}: I give (?P<g>.+), I get (?P<w>.+)", self.n_agreed),
            # v3g (plans): notes of a promise with a place and a time, and of a promise to bring
            (rf"waited for {B} (?P<due>{PW}) with the (?P<x>.+) I promised, and .+ didn't come; I'll hand it over "
             rf"when we next meet", self.n_missed_alone),
            (rf"promised {B} to bring them (?P<x>.+?) (?P<due>{PW})", self.n_bring_out),
            (rf"{A} promised to bring me (?P<x>.+?) (?P<due>{PW}) and didn't", self.n_breach_in),
            (rf"{A} promised to bring me (?P<x>.+?) (?P<due>{PW})", self.n_bring_in),
            (rf"promised {B} to (?P<v>meet|come and find|come and see) them (?P<due>{PW})", self.n_vow_out),
            (rf"{A} promised to (?P<v>meet|come and find|come and see) me (?P<due>{PW}) and didn't come",
             self.n_breach_come_in),
            (rf"{A} promised to (?P<v>meet|come and find|come and see) me (?P<due>{PW})", self.n_vow_in),
            (rf"didn't hand {B} the (?P<x>.+) I promised (?P<due>{PW})", self.n_breach_out),
            (rf"didn't go to find {B} as I promised (?P<due>{PW})", self.n_breach_come_out),
            (rf"met {B} {PL}, as I promised", self.n_kept_come_out),
            (rf"{A} met me {PL}, as they promised", self.n_kept_come_in),
            (rf"waited for {B} (?P<due>{PW}) as I promised, and .+ didn't come", self.n_kept_alone_out),
            (rf"{A} waited for me (?P<due>{PW}) as they promised, and I didn't come", self.n_kept_alone_in),
            (rf"promised {B} to come and find them (?P<due>by \w+ on Day \d+)", self.n_vow_out),
            (rf"{A} promised to come and find me (?P<due>by \w+ on Day \d+) and didn't come", self.n_breach_come_in),
            (rf"{A} promised to come and find me (?P<due>by \w+ on Day \d+)", self.n_vow_in),
            (rf"{A} promised me (?P<x>.+) (?P<due>by \w+ on Day \d+) and didn't hand it over", self.n_breach_in),
            (rf"didn't hand {B} the (?P<x>.+) I promised (?P<due>by \w+ on Day \d+)", self.n_breach_out),
            (rf"didn't go to find {B} as I promised (?P<due>by \w+ on Day \d+)", self.n_breach_come_out),
            (rf"promised {B} (?P<x>.+) (?P<due>by \w+ on Day \d+)", self.n_promise_out),
            (rf"{A} promised me (?P<x>.+) (?P<due>by \w+ on Day \d+)", self.n_promise_in),
            (rf"couldn't find {B} to hand over the (?P<x>.+) I owe; I'll try again (?P<due>by \w+ on Day \d+)", self.n_missed),
            (rf"couldn't find {B} to hand over the (?P<x>.+) I owe; I'll hand it over when we next meet", self.n_missed_owed),
            (rf"handed {B} the (?P<x>.+) I owed", self.n_kept_out),
            (rf"{A} handed me the (?P<x>.+) they owed me", self.n_kept_in),
            (rf"went to find {B}, as I promised", self.n_kept_come_out),
            (rf"{A} came to find me, as they promised", self.n_kept_come_in),
            (rf"handed {B} the (?P<x>.+) I had promised, late", self.n_mended_out),
            (rf"{A} handed me the (?P<x>.+) they had promised, late", self.n_mended_in),
            (rf"went to find {B} as I had promised, late", self.n_mended_come_out),
            (rf"{A} came to find me as they had promised, late", self.n_mended_come_in),
            (rf"{A} asked me for food, and I said no", self.n_plea_no_in),
            (rf"asked {B} for food, and they said no", self.n_plea_no_out),
            (rf"borrowed 1 food from {B}; I owe them (?P<n>\d+) coin (?P<due>by \w+ on Day \d+)", self.n_borrowed),
            (rf"lent 1 food to {B}; they owe me (?P<n>\d+) coin (?P<due>by \w+ on Day \d+)", self.n_lent),
            (rf"{A} asked me for (?P<w>.+)", self.n_offered_in),
            (rf"{A} offered me (?P<g>.+) for (?P<w>.+)", self.n_offered_in),
            (rf"I asked {B} for (?P<w>.+)", self.n_offered_out),
            (rf"I promised {B} (?P<g>.+)", self.n_offered_out),
            (rf"I offered {B} (?P<g>.+) for (?P<w>.+)", self.n_offered_out),
            (rf"I left before {B} answered my offer", self.n_gone),
            (rf"{B} turned down what I offered", self.n_turned),
            (rf"{B} turned down my offer of (?P<g>.+) for (?P<w>.+)", self.n_turned),
            (rf"traded with {B}: gave (?P<g>.+), got (?P<w>.+)", self.n_traded),
        ]]

    # Each returns None (backed) or why not, given the holder h, the note's tick t and the build index i.
    def _find(self, t, i, kinds, pred):
        return any(pred(e) for e in self.log.evs(t, i, kinds))

    def _id(self, m, g):
        return self.log.ids.get(m.group(g))

    def _aim_settled(self, h, who, side, t, i, m):
        """aim_on: the holder's intention about `who` on `side`, set in the note's words, ended "settled" at tick t."""
        L = self.log
        if not L.aim_on:
            return "no aim_on row"
        for e in L.evs(t, i, ("life",)):
            x = e.data.get("aim_end") or {}
            if e.actor == h and x.get("why") == "settled" and x.get("who") == who and x.get("on") == side:
                s = L.ev[x["set"]].data.get("aim") or {} if 0 <= x.get("set", -1) < len(L.ev) else {}
                if s.get("do") == m.group("do") and s.get("on") == side:
                    return None
                return "the intention ended was set in other words"
        return "no intention ended settled on that side"

    def n_aim_settled_mine(self, h, t, i, m):
        return self._aim_settled(h, self._id(m, "b"), "mine", t, i, m)

    def n_aim_settled_theirs(self, h, t, i, m):
        return self._aim_settled(h, self._id(m, "a"), "theirs", t, i, m)

    def n_aim_settled_come_mine(self, h, t, i, m):  # aim_comes: its promise to come to them, over
        if not self.log.aim_comes:
            return "no aim_comes row"
        self.cov["note/aimcomes_settled"] += 1
        return self._aim_settled(h, self._id(m, "b"), "come_mine", t, i, m)

    def n_aim_settled_come_theirs(self, h, t, i, m):  # aim_comes: their promise to come to it, over
        if not self.log.aim_comes:
            return "no aim_comes row"
        self.cov["note/aimcomes_settled"] += 1
        return self._aim_settled(h, self._id(m, "a"), "come_theirs", t, i, m)

    def n_wake(self, h, t, i, m):
        return None if self._find(t, i, ("wake",), lambda e: e.actor == h) else "no wake"

    def n_talk(self, h, t, i, m):
        b, pl = self._id(m, "b"), m.group("pl")
        return None if self._find(t, i, ("talk",), lambda e: {e.actor, e.data["with"]} == {h, b}
                                  and str(e.data.get("place")) == pl) else "no talk"

    def n_snub(self, h, t, i, m):
        b = self._id(m, "b")
        return None if self._find(t, i, ("snub",), lambda e: e.actor == h and e.data["with"] == b) else "no snub"

    def n_meet_out(self, h, t, i, m):
        b, pl = self._id(m, "b"), m.group("pl")
        return None if self._find(t, i, ("meet",), lambda e: e.actor == h and e.data["with"] == b
                                  and str(e.data.get("place")) == pl) else "no meet"

    def n_meet_in(self, h, t, i, m):
        a, pl = self._id(m, "a"), m.group("pl")
        return None if self._find(t, i, ("meet",), lambda e: e.actor == a and e.data["with"] == h
                                  and str(e.data.get("place")) == pl) else "no meet"

    def _gift(self, giver, getter, x, t, i):
        """A gift of `x` ("2 coin", "1 food", a thing's words) from giver to getter at t: a give receipt, an offer
        that wanted nothing, a thing handed."""
        def ok(e):
            d = e.data
            if e.kind == "receipt" and e.actor == giver and d.get("to") == getter and d.get("ok"):
                if d.get("action") in ("give_food", "give_coin"):
                    w = "food" if d["action"] == "give_food" else "coin"
                    return d.get("why") != "paid" and x == f"{d.get(w)} {w}"  # v4-11: a paid give has its own notes
                if d.get("action") not in ("offer", "ask_food", "ask_kin", "buy_from", "trade", "settle", "say",
                                           "hail", "steal"):
                    return True  # a thing handed: its words aren't read here
            if e.kind == "deal" and d.get("from") == giver and d.get("to") == getter and d.get("ok") \
                    and d.get("move") == "offer" and empty(d.get("gets", {})):
                return side_words(d["gives"]) in (x, None)
            return False
        return self._find(t, i, ("receipt", "deal"), ok)

    def n_gave_out(self, h, t, i, m):
        b, x = self._id(m, "b"), m.group("x")
        if x == "food":  # ask_kin: "gave food to B" (B asked)
            return None if self._find(t, i, ("receipt",), lambda e: e.actor == b and e.data.get("to") == h
                                      and e.data.get("action") == "ask_kin" and e.data.get("ok")) else "no kin give"
        return None if self._gift(h, b, x, t, i) else "no gift"

    def n_gave_in(self, h, t, i, m):
        a, x = self._id(m, "a"), m.group("x")
        if x == "food":
            return None if self._find(t, i, ("receipt",), lambda e: e.actor == h and e.data.get("to") == a
                                      and e.data.get("action") == "ask_kin" and e.data.get("ok")) else "no kin give"
        return None if self._gift(a, h, x, t, i) else "no gift"

    def _asked_give(self, giver, asker, w, n, t, i):
        """`giver` handed `asker` n w because asker asked: an ask_food receipt, a talk deal, or a keyed ask (deal-1)."""
        def ok(e):
            d = e.data
            if e.kind == "receipt":
                return e.actor == asker and d.get("to") == giver and d.get("action") == "ask_food" and d.get("ok") \
                    and w == "food" and n == 1
            if e.kind == "deal" and d.get("ok") and d.get("from") == giver and d.get("to") == asker \
                    and d.get("move") in ("asks_food",) and w == "food" and n == 1 and not d.get("coin"):
                return True
            if e.kind == "deal" and d.get("ok") and d.get("move") == "offer" and d.get("from") == asker \
                    and d.get("to") == giver and empty(d.get("gives", {})):
                return side_words(d["gets"]) == f"{n} {w}"
            return False
        return self._find(t, i, ("receipt", "deal"), ok)

    def n_gave_asked_out(self, h, t, i, m):
        return None if self._asked_give(h, self._id(m, "b"), m.group("w"), int(m.group("n")), t, i) else "no give"

    def n_gave_asked_in(self, h, t, i, m):
        return None if self._asked_give(self._id(m, "a"), h, m.group("w"), int(m.group("n")), t, i) else "no give"

    def n_kin_no(self, h, t, i, m):
        a = self._id(m, "a")
        return None if self._find(t, i, ("receipt",), lambda e: e.actor == h and e.data.get("to") == a
                                  and e.data.get("action") == "ask_kin" and not e.data.get("ok")
                                  and e.data.get("why") == "kin refused") else "no kin refusal"

    def n_share_no(self, h, t, i, m):
        a, act = self._id(m, "a"), "buy_from" if m.group("v") == "sell me" else "ask_food"

        def ok(e):
            d = e.data
            if e.kind == "receipt":
                return e.actor == h and d.get("to") == a and d.get("action") == act and d.get("why") == "refused"
            return e.kind == "reply" and e.actor == a and d.get("with") == h and d.get("answer") == "no"
        return None if self._find(t, i, ("receipt", "reply"), ok) else "no refusal"

    def _sale(self, seller, buyer, n, t, i, paid=0):
        def ok(e):
            d = e.data
            if e.kind == "receipt":
                return e.actor == buyer and d.get("to") == seller and d.get("action") == "buy_from" and d.get("ok") \
                    and self.log.px.get(e.id) == n and not paid
            return e.kind == "deal" and d.get("ok") and d.get("from") == seller and d.get("to") == buyer \
                and d.get("move") == "wants_to_buy_food" and d.get("coin") == n - paid and d.get("paid", 0) == paid
        return self._find(t, i, ("receipt", "deal"), ok)

    def n_bought_paid(self, h, t, i, m):  # v3r, buy x hands: the whole price, part of it the line's own gift
        return None if self._sale(self._id(m, "b"), h, int(m.group("n")), t, i, int(m.group("p"))) else "no sale"

    def n_sold_paid(self, h, t, i, m):
        return None if self._sale(h, self._id(m, "a"), int(m.group("n")), t, i, int(m.group("p"))) else "no sale"

    def n_bought(self, h, t, i, m):
        return None if self._sale(self._id(m, "b"), h, int(m.group("n")), t, i) else "no sale"

    def n_sold(self, h, t, i, m):
        return None if self._sale(h, self._id(m, "a"), int(m.group("n")), t, i) else "no sale"

    def _steal(self, thief, victim, success, t, i, noticed=None):
        return self._find(t, i, ("receipt",), lambda e: e.actor == thief and e.data.get("action") == "steal"
                          and e.data.get("victim") == victim and bool(e.data.get("success")) == success
                          and (noticed is None or bool(e.data.get("noticed")) == noticed))

    def n_stole(self, h, t, i, m):
        return None if self._steal(h, self._id(m, "b"), True, t, i) else "no theft"

    def n_caught(self, h, t, i, m):
        return None if self._steal(h, self._id(m, "b"), False, t, i) else "no attempt"

    def n_robbed(self, h, t, i, m):
        return None if self._steal(self._id(m, "a"), h, True, t, i, True) else "no noticed theft"

    def n_rob_tried(self, h, t, i, m):
        return None if self._steal(self._id(m, "a"), h, False, t, i, True) else "no attempt"

    def n_tithe(self, h, t, i, m):
        n = int(m.group("n"))
        return None if self._find(t, i, ("tithe",), lambda e: e.actor == h and e.data.get("coin") == n) else "no tithe"

    def _trade(self, buyer, seller, w, n, t, i):
        if self.log.goods:  # v3h: the receipt's goods, in words, are the seller's own good, at the note's coin
            own = self.log.sells(seller) if self.log.split else [self.log.good_of.get(self.log.role.get(seller))]
            return self._find(t, i, ("receipt",), lambda e: e.actor == buyer
                              and e.data.get("action") in ("trade", "buy_good", "haggle")  # v3m: a haggle's sale too
                              and e.data.get("ok") and e.data.get("to") == seller and e.data.get("coin") == n
                              and len(e.data.get("goods", {})) == 1 and list(e.data["goods"])[0] in own  # split
                              and all(good_count(g, c) == w for g, c in e.data["goods"].items()))
        if OLD_INPUT.get(self.log.role.get(seller)) != w:
            return False
        return self._find(t, i, ("receipt",), lambda e: e.actor == buyer and e.data.get("action") in ("trade", "buy_good")
                          and e.data.get("ok") and e.data.get("to") == seller and e.data.get("coin") == n)

    # ---------------------------------------------------------------- v3m, choose-1
    def _chosen(self, buyer, seller, action, ok, why, w, t, i, food=None, one=True):
        """A choose-1 receipt of `buyer`'s at `seller`: its action, outcome and why, and where it moved a good, that
        good in words (`w`: "1 tool" where `one`, else the bare word "tools")."""
        def match(e):
            d = e.data
            if not (e.actor == buyer and d.get("to") == seller and d.get("action") == action
                    and bool(d.get("ok")) == ok and (why is None or d.get("why") == why)):
                return False
            if food is not None and d.get("food") != food:
                return False
            if ok:
                (g, n), = d["goods"].items()
                return good_count(g, n) == w
            return self.log.good_of.get(self.log.role.get(seller)) is None or True
        return self._find(t, i, ("receipt",), match)

    def _bare_of(self, seller):
        g = self.log.good_of.get(self.log.role.get(seller))
        return self.log.input_word(self.log.role.get(seller)) if g else None

    def n_barter_out(self, h, t, i, m):
        return None if self._chosen(h, self._id(m, "b"), "barter", True, None, m.group("w"), t, i, food=1) else "no barter"

    def n_barter_in(self, h, t, i, m):
        return None if self._chosen(self._id(m, "a"), h, "barter", True, None, m.group("w"), t, i, food=1) else "no barter"

    def n_kin_good_in(self, h, t, i, m):
        a = self._id(m, "a")
        ok = a in self.log.fam.get(h, ()) and self._chosen(h, a, "kin_good", True, None, m.group("w"), t, i)
        return None if ok else "no kin gift"

    def n_kin_good_out(self, h, t, i, m):
        b = self._id(m, "b")
        ok = b in self.log.fam.get(h, ()) and self._chosen(b, h, "kin_good", True, None, m.group("w"), t, i)
        return None if ok else "no kin gift"

    def _refused(self, buyer, seller, action, why, w, t, i):
        return self._find(t, i, ("receipt",), lambda e: e.actor == buyer and e.data.get("to") == seller
                          and e.data.get("action") == action and not e.data.get("ok") and e.data.get("why") == why
                          and w in self._words_of(e, seller, buyer))

    def _words_of(self, e, seller, buyer):
        """The bare words of the good a choose-1 refusal was about: the seller's own good (haggle, barter), or for
        kin, the good the asker's trade uses that its call was about (any of its trade's goods)."""
        if self.log.split:  # v4: a split world's chosen act names its good by its run's need (its trade_due)
            g = self.log.run_need(buyer, seller, e.id)
            if g in (self.log.goods or {}):
                return {good_bare(g)}
        out = set()
        for g, row in (self.log.goods or {}).items():
            role = self.log.role.get(seller if e.data["action"] != "kin_good" else buyer)
            if (e.data["action"] != "kin_good" and row.get("maker") == role) or \
                    (e.data["action"] == "kin_good" and role in row.get("users", ())):
                out.add(good_bare(g))
        return out

    def n_haggle_no_out(self, h, t, i, m):
        return None if self._refused(h, self._id(m, "a"), "haggle", "refused", m.group("w"), t, i) else "no refused haggle"

    def n_haggle_no_in(self, h, t, i, m):
        return None if self._refused(self._id(m, "a"), h, "haggle", "refused", m.group("w"), t, i) else "no refused haggle"

    def n_barter_no_out(self, h, t, i, m):
        return None if self._refused(h, self._id(m, "a"), "barter", "refused", m.group("w"), t, i) else "no refused barter"

    def n_barter_no_in(self, h, t, i, m):
        return None if self._refused(self._id(m, "a"), h, "barter", "refused", m.group("w"), t, i) else "no refused barter"

    def n_kin_good_no_out(self, h, t, i, m):
        return None if self._refused(h, self._id(m, "a"), "kin_good", "kin refused", m.group("w"), t, i) else "no kin refusal"

    def n_kin_good_no_in(self, h, t, i, m):
        return None if self._refused(self._id(m, "b"), h, "kin_good", "kin refused", m.group("w"), t, i) else "no kin refusal"

    def n_kin_good_none(self, h, t, i, m):
        return None if self._refused(h, self._id(m, "a"), "kin_good", "none to sell", m.group("w"), t, i) else "no kin ask"

    def n_kin_good_busy(self, h, t, i, m):  # v3n
        a = self._id(m, "a")
        return None if self._find(t, i, ("receipt",), lambda e: e.actor == h and e.data.get("to") == a
                                  and e.data.get("action") == "kin_good" and e.data.get("why") == "busy"
                                  and not e.data.get("ok")) else "no unanswered kin ask"

    def n_said_choose(self, h, t, i, m):
        a = self._id(m, "a")
        return None if self._find(t, i, ("said_choose",), lambda e: e.actor == a and e.data.get("to") == h
                                  and e.data.get("says") == m.group("q")) else "no such words"

    def n_thought(self, h, t, i, m):
        def mine(e):
            if e.actor != h:
                return False
            try:
                th = json.loads(e.mind["raw_output"]).get("thought")
            except (ValueError, TypeError, AttributeError):
                return False
            return isinstance(th, str) and th[:200] == m.group("q")
        return None if self._find(t, i, ("mind_choose",), mine) else "no such thought"

    def n_none_to_sell(self, h, t, i, m):
        a = self._id(m, "a")
        if self.log.goods and self.log.split:  # split: the good the run named, or for a buy by hand one the buyer uses
            def named(e):
                if e.data["action"] == "buy_good":
                    g = next((self.log.ev[p].data.get("good") for p in e.parents
                              if self.log.ev[p].data.get("action") == "buy_good"), None)
                    if g is not None:  # split-2: a buy that names its good failed for that good and no other
                        return g in self.log.sells(a) and GOOD_WORDS[g][2] == m.group("w")
                    return any(GOOD_WORDS[g][2] == m.group("w") for g in self.log.sells(a, h))
                g = self.log.run_need(h, a, e.id)
                return g in self.log.sells(a) and GOOD_WORDS[g][2] == m.group("w")
            return None if self._find(t, i, ("receipt",), lambda e: e.actor == h
                                      and e.data.get("action") in ("trade", "buy_good", "haggle", "barter")
                                      and not e.data.get("ok") and e.data.get("why") == "none to sell"
                                      and e.data.get("to") == a and named(e)) else "no failed trade"
        if not self.log.goods or self.log.input_word(self.log.role.get(a)) != m.group("w"):
            return "no such good"
        return None if self._find(t, i, ("receipt",), lambda e: e.actor == h
                                  and e.data.get("action") in ("trade", "buy_good", "haggle", "barter")
                                  and not e.data.get("ok") and e.data.get("why") == "none to sell"
                                  and e.data.get("to") == a) else "no failed trade"

    def _dose(self, sick, giver, t, i):
        return self._find(t, i, ("spent",), lambda e: e.actor == sick and e.data.get("on") == "sick"
                          and e.data.get("goods") == {"remedy": 1} and e.data.get("from") == giver)

    def n_dose_own(self, h, t, i, m):
        return None if self._dose(h, None, t, i) else "no remedy taken"

    def n_dose_from(self, h, t, i, m):
        return None if self._dose(h, self._id(m, "a"), t, i) else "no remedy taken"

    def n_dose_gave(self, h, t, i, m):
        return None if self._dose(self._id(m, "b"), h, t, i) else "no remedy taken"

    def n_trade_out(self, h, t, i, m):
        return None if self._trade(h, self._id(m, "b"), m.group("w"), int(m.group("n")), t, i) else "no trade"

    def n_trade_in(self, h, t, i, m):
        return None if self._trade(self._id(m, "a"), h, m.group("w"), int(m.group("n")), t, i) else "no trade"

    def n_ate(self, h, t, i, m):
        b = self._id(m, "b")
        return None if self._find(t, i, ("eat",), lambda e: e.actor == h and e.data.get("household") == b) else "no meal"

    def n_ate_mine(self, h, t, i, m):
        a = self._id(m, "a")
        return None if self._find(t, i, ("eat",), lambda e: e.actor == a and e.data.get("household") == h) else "no meal"

    def _purse(self, buyer, giver, t, i, m):
        n, w = int(m.group("n")), m.group("w")
        return None if self.log.goods and self._find(
            t, i, ("purse",), lambda e: e.actor == buyer and e.data.get("from") == giver and e.data.get("coin") == n
            and GOOD_WORDS.get(e.data.get("good"), ("", "", None))[2] == w) else "no coin from the household"

    def n_purse_in(self, h, t, i, m):
        return self._purse(h, self._id(m, "a"), t, i, m)

    def n_purse_out(self, h, t, i, m):
        return self._purse(self._id(m, "b"), h, t, i, m)

    def n_winter(self, h, t, i, m):
        n = int(m.group("n"))
        return None if self._find(t, i, ("receipt",), lambda e: e.actor == h and e.data.get("action") == "buy_food"
                                  and e.data.get("food") == n and e.data.get("stock")) else "no buy"

    def n_buy(self, h, t, i, m):
        return None if self._find(t, i, ("receipt",), lambda e: e.actor == h and e.data.get("action") == "buy_food"
                                  and e.data.get("ok") and (e.data.get("food") or 0) > 0) else "no buy"

    def n_stall_buy(self, h, t, i, m):
        n, w = int(m.group("n")), m.group("w")
        return None if self.log.goods and self._find(
            t, i, ("receipt",), lambda e: e.actor == h and e.data.get("action") in ("stall_buy", "buy_at_stall") and e.data.get("ok")
            and e.data.get("coin") == n and len(e.data.get("goods", {})) == 1
            and all(good_count(g, c) == w for g, c in e.data["goods"].items())) else "no buy at the goods stall"

    def n_alms(self, h, t, i, m):
        n = int(m.group("n"))
        return None if self._find(t, i, ("alms",), lambda e: e.actor == h and e.data.get("coin") == n) else "no alms"

    def _quoted(self, q, text, n):
        return text.replace('"', "'")[:n] == q

    def n_refused(self, h, t, i, m):
        """refgift: "A offered me <amount><how>. Nothing changed hands.": the log refused, at t and before the prompt,
        a typed gift from A to h (Log._refused) whose reading read the note's good and count, for the note's reason:
        "had none" (a count of all) and "didn't have it" (a count of N) the body's lack ("no G to give"), "had left"
        the receiver gone ("target not here"), "had fallen asleep" it asleep ("target asleep")."""
        if not REFUSED["on"]:
            return "a refused gift's note in a checkout without them"
        L, a = self.log, self._id(m, "a")
        g, n = (m.group("ga"), "all") if m.group("ga") else (m.group("gn"), m.group("n"))
        how = m.group("how")
        why = "target not here" if "left" in how else "target asleep" if "asleep" in how else f"no {g} to give"
        if why == f"no {g} to give" and (n == "all") != ("none" in how):
            return "refused, in the words of another count"
        if any(rid < i and L.ev[rid].tick == t and (giver, to, gg, nn, w) == (a, h, g, n, why)
               for rid, _, _, w, gg, nn, giver, to in L.gift_refused):
            self.cov[f"refused/{why.replace(' ', '_')}/{g}/{'all' if n == 'all' else 'n'}"] += 1  # which kinds were read
            return None
        return "no refusal"

    def n_said_in(self, h, t, i, m):
        a, q = self._id(m, "a"), m.group("q")
        if self._find(t, i, ("spoke",), lambda e: e.actor == a and e.data["to"] == h and e.data["text"] == q):
            return None  # v3p, living-1
        if self._find(t, i, ("voiced",), lambda e: e.actor == a and e.data.get("turn") == "sayback"
                      and e.data.get("to") == h and self._quoted(q, e.data.get("says", ""), 200)):
            self.cov["note:sayback_in"] += 1
            return None  # v4-10, R4: a line said back to h (its words are read in sayback_sweep)
        return None if self._find(t, i, ("said", "reply"), lambda e: e.actor == a and e.data.get("with") == h and (
            self._quoted(q, e.data.get("text", ""), 120) if e.kind == "said" else
            self._quoted(q, e.data.get("says", ""), 200))) else "no line"

    def n_said_out(self, h, t, i, m):
        b, q = self._id(m, "b"), m.group("q")
        if self._find(t, i, ("spoke",), lambda e: e.actor == h and e.data["to"] == b and e.data["text"] == q):
            return None  # v3p, living-1
        return None if self._find(t, i, ("said",), lambda e: e.actor == h and e.data.get("with") == b
                                  and self._quoted(q, e.data.get("text", ""), 120)) else "no line"

    QUOTE_RX = re.compile(r"I can sell you 1 food for (?P<n>\d+) coin(?:\. You've handed me (?P<p>\d+) of it already, so "
                          r"that's (?P<d>\d+) more|, and you've handed me that already)?\. Do you want it\?$")

    @staticmethod
    def quote_words(price, paid=0):  # v3s: the seller's quote, in this file's own words
        if paid >= price:
            return f"I can sell you 1 food for {price} coin, and you've handed me that already. Do you want it?"
        if paid:
            return (f"I can sell you 1 food for {price} coin. You've handed me {paid} of it already, so that's "
                    f"{price - paid} more. Do you want it?")
        return f"I can sell you 1 food for {price} coin. Do you want it?"

    def quote_bad(self, h, b, t, i, q):
        """v3s: the quote h said to b at t (the reply's words `q`) against the sell_to ask h filed then, and the price
        in force when b's line was said. None where it agrees."""
        L = self.log
        asks = [e for e in L.evs(t, i, ("ask",)) if e.actor == h and e.data.get("action") == "sell_to"
                and e.data.get("to") == b]
        if len(asks) != 1:
            return f"{len(asks)} sell_to asks with the quote"
        d = asks[0].data
        price, paid = d.get("price"), d.get("paid", 0)
        if q != self.quote_words(price, paid):
            return f"words not the quote of {price} paid {paid}"
        said = [j for j in range(asks[0].id - 1, -1, -1) if L.ev[j].kind == "said" and L.ev[j].actor == b
                and L.ev[j].data.get("with") == h]
        if not said:
            return "no line of the buyer's before the quote"
        if L.px.get(said[0]) != price:
            return f"price {price}, in force at the line {L.px.get(said[0])}"
        return None

    def n_told_reply(self, h, t, i, m):
        b, q = self._id(m, "b"), m.group("q")
        if not self._find(t, i, ("reply",), lambda e: e.actor == h and e.data.get("with") == b
                          and self._quoted(q, e.data.get("says", ""), 200)):
            if self._find(t, i, ("voiced",), lambda e: e.actor == h and e.data.get("turn") == "sayback"
                          and e.data.get("to") == b and self._quoted(q, e.data.get("says", ""), 200)):
                self.cov["note:sayback"] += 1
                return None  # v4-10, R4: a line h said back (its words are read in sayback_sweep)
            return "no reply"
        if self.QUOTE_RX.match(q):  # v3s: the two-step buy's quote, against the ask and the price
            why = self.quote_bad(h, b, t, i, q)
            if why:
                self.qbad.append((h, t, i, q, why))
            self.cov["note:quote"] += 1
        return None

    def n_told_claim(self, h, t, i, m):
        """"Y told me[ about S, whom I've never met][, as F asked]: <claim>": a talk or a `told` at t gave h a claim
        from y, whose origin the claim fits; never-met only where h hadn't met S; "as F asked" only by a `told`."""
        L, y = self.log, self._id(m, "y")
        gave = [e for e in L.evs(t, i, ("talk", "told")) if (h, e.id) in L.src and L.src[(h, e.id)][2] == y
                and not (L.hearsay and L.src[(h, e.id)][1] >= len(L.quote))]  # relay-4: hearsay names no teller
        if not gave:
            return "not told then"
        if m.group("asked") and not any(e.kind == "told" for e in gave):
            return "as asked, but no told"
        if not m.group("asked") and all(e.kind == "told" for e in gave):
            return "told for a tell, said plain"
        why, o = None, None
        for e in gave:
            why, o = self.find_claim(m.group("c"), h, None, via=e.id, before=i, first=False, out_before=e.id)
            if why is None:
                break
        if why is not None:
            return "claim: " + why
        if m.group("about"):
            s = self._id(m, "s")
            if L.met(h, s, gave[0].id):
                return "never met, but met: " + self.contact_why(h, s)
        return None

    def n_heard_say(self, h, t, i, m):
        """v3, relay-4: "heard people say[ about S, whom I've never met]: <claim>": a talk at t gave h a claim past
        the last quoted hop (hearsay), whose origin the claim fits; never-met only where h hadn't met S."""
        L = self.log
        if not L.hearsay:
            return "hearsay in a world without it"
        gave = [e for e in L.evs(t, i, ("talk",)) if (h, e.id) in L.src and L.src[(h, e.id)][1] >= len(L.quote)]
        if not gave:
            return "no hearsay then"
        why = None
        for e in gave:
            why, o = self.find_claim(m.group("c"), h, None, via=e.id, before=i, first=False, out_before=e.id)
            if why is None:
                break
        if why is not None:
            return "claim: " + why
        if m.group("about"):
            s_ = self._id(m, "s")
            if L.met(h, s_, gave[0].id):
                return "never met, but met: " + self.contact_why(h, s_)
        return None

    def n_tell(self, h, t, i, m):
        p, b = self._id(m, "p"), self._id(m, "b")
        return None if self._find(t, i, ("tell",), lambda e: e.actor == h and e.data["to"] == b
                                  and e.data["for"] == p) else "no tell"

    def n_told(self, h, t, i, m):
        p, b = self._id(m, "p"), self._id(m, "b")
        return None if self._find(t, i, ("told",), lambda e: e.actor == h and e.data["to"] == b
                                  and e.data["for"] == p) else "no told"

    def n_lapsed(self, h, t, i, m):
        p, b = self._id(m, "p"), self._id(m, "b")
        return None if self._find(t, i, ("lapsed",), lambda e: e.actor == h and e.data["to"] == b
                                  and e.data["for"] == p) else "no lapse"

    def n_come(self, h, t, i, m):
        a = self._id(m, "a")
        return None if self._find(t, i, ("come",), lambda e: e.actor == h and e.data["to"] == a) else "no come"

    def n_came(self, h, t, i, m):
        b = self._id(m, "b")
        return None if self._find(t, i, ("came",), lambda e: e.actor == h and e.data["to"] == b) else "no came"

    def n_come_lapsed(self, h, t, i, m):
        a = self._id(m, "a")
        return None if self._find(t, i, ("come_lapsed",), lambda e: e.actor == h and e.data["to"] == a) else "no lapse"

    def n_sick(self, h, t, i, m):
        b = self._id(m, "b") if "b" in m.groupdict() and m.group("b") else None

        def ok(e):
            d = e.data
            if e.actor != h:
                return False
            if b is None:
                return d.get("near") is None
            pl = m.group("pl")
            return d.get("near") == b and (d.get("place") is None if pl is None
                                           else str(d.get("place")).replace("_", " ") == pl)
        return None if self._find(t, i, ("sick",), ok) else "no sick"

    def n_recover(self, h, t, i, m):
        return None if self._find(t, i, ("recover",), lambda e: e.actor == h) else "no recover"

    def n_seen_sick(self, h, t, i, m):
        b = self._id(m, "b")
        return None if self._find(t, i, ("sick_news",), lambda e: e.actor == h and e.data.get("about") == b
                                  and e.data.get("how") == "seen") else "no news"

    def n_heard_sick(self, h, t, i, m):
        a, b = self._id(m, "a"), self._id(m, "b")
        return None if self._find(t, i, ("sick_news",), lambda e: e.actor == h and e.data.get("about") == b
                                  and e.data.get("by") == a) else "no news"

    def n_fire(self, h, t, i, m):
        fam = self.log.family_of.get(h)
        return None if self._find(t, i, ("fire",), lambda e: e.data.get("family") == fam) else "no fire"

    def _contract_at(self, t, i, pred):
        return [e for e in self.log.evs(t, i, ("contract",)) if pred(e)]

    def n_agreed(self, h, t, i, m):
        b, g, w = self._id(m, "b"), m.group("g"), m.group("w")
        for e in self._contract_at(t, i, lambda e: set(e.data["parties"]) == {h, b} and not e.data.get("proposed")):
            off = next((self.log.ev[p] for p in reversed(e.parents) if self.log.ev[p].kind == "offered"), None)
            if off is None:  # parents: the offer, the answer, the decision, the deal
                off = next((self.log.ev[o] for o in reversed(self.log.offered.get((e.actor, b if e.actor == h else h), []))
                            if o < e.id), None)
            if off is None:
                continue
            gg, ww = terms(off.data["gives"], off.data["gets"], off.data["later"])
            mine = (ww, gg) if off.actor != h else (gg, ww)  # h gives what h's side of the offer gives
            if gg is None or ww is None or (g, w) == (mine[0] or "nothing", mine[1] or "nothing"):
                return None
            return f"terms differ: {mine}"
        return "no contract"

    def _clause_of(self, e, by, to, kind=None):
        return [c for c in e.data["clauses"] if c["by"] == by and c["to"] == to and (kind is None or c["kind"] == kind)]

    def _plea_at(self, t, i, asker, asked, pred=lambda d: True):
        return [e for e in self.log.evs(t, i, ("plea",)) if e.actor == asker and e.data["to"] == asked and pred(e.data)]

    def n_plea_no_out(self, h, t, i, m):
        return None if self._plea_at(t, i, h, self._id(m, "b"), lambda d: not d["yes"]) else "no plea said no"

    def n_plea_no_in(self, h, t, i, m):
        return None if self._plea_at(t, i, self._id(m, "a"), h, lambda d: not d["yes"]) else "no plea said no"

    def _lend(self, t, i, borrower, lender, n, due):
        for e in self._contract_at(t, i, lambda e: e.data.get("between") is not None):
            food = self._clause_of(e, lender, borrower, "hand")
            coin = self._clause_of(e, borrower, lender, "hand")
            if food and coin and food[0]["what"] == {"food": 1} and coin[0]["what"] == {"coin": int(n)} \
                    and due_words(coin[0]["due"]) == due:
                return None
        return "no loan"

    def n_borrowed(self, h, t, i, m):
        return self._lend(t, i, h, self._id(m, "b"), m.group("n"), m.group("due"))

    def n_lent(self, h, t, i, m):
        return self._lend(t, i, self._id(m, "b"), h, m.group("n"), m.group("due"))

    def n_promise_out(self, h, t, i, m):
        b, x, due = self._id(m, "b"), m.group("x"), m.group("due")
        for e in self._contract_at(t, i, lambda e: (e.actor == h or e.data.get("between") is not None)
                                   and e.data.get("proposed")):
            for c in self._clause_of(e, h, b, "hand"):
                if side_words(c["what"]) == x and cdue(c, c["due"]) == due:
                    return None
        return "no promise"

    def n_promise_in(self, h, t, i, m):
        a, x, due = self._id(m, "a"), m.group("x"), m.group("due")
        for e in self._contract_at(t, i, lambda e: (e.actor == a or e.data.get("between") is not None)
                                   and e.data.get("proposed")):
            for c in self._clause_of(e, a, h, "hand"):
                if side_words(c["what"]) == x and cdue(c, c["due"]) == due:
                    return None
        return "no promise"

    def _bring(self, by, to, t, i, x, due):  # v3g: a promise to bring, made by `by` from its own reply
        ok = any(side_words(c["what"]) == x and cdue(c, c["due"]) == due  # v4-7: or on its own word (two-way)
                 for e in self._contract_at(t, i, lambda e: e.actor == by and (e.data.get("bring") is not None
                                                                              or e.data.get("twoway") is not None))
                 for c in self._clause_of(e, by, to, "hand"))
        return None if ok else "no promise to bring"

    def n_bring_out(self, h, t, i, m):
        return self._bring(h, self._id(m, "b"), t, i, m.group("x"), m.group("due"))

    def n_bring_in(self, h, t, i, m):
        return self._bring(self._id(m, "a"), h, t, i, m.group("x"), m.group("due"))

    def n_missed_alone(self, h, t, i, m):
        b, x, due = self._id(m, "b"), m.group("x"), m.group("due")
        L = self.log
        for e in L.evs(t, i, ("missed",)):
            rec = L.contracts.get(e.data["contract"])
            c = rec["clauses"][e.data["clause"]] if rec else None
            if e.actor == h and e.data.get("to") == b and e.data.get("due") is None and e.data.get("why") == "alone" \
                    and c is not None and side_words(c["what"]) == x and due in [cdue(c, d) for d in c["dues"]]:
                return None
        return "no wait alone"

    def _kept_alone(self, by, to, t, i, due):
        L = self.log
        for e in L.evs(t, i, ("kept",)):
            rec = L.contracts.get(e.data["contract"])
            c = rec["clauses"][e.data["clause"]] if rec else None
            if e.actor == by and e.data.get("to") == to and e.data.get("alone") == 1 and c is not None \
                    and due in [cdue(c, d) for d in c["dues"]]:
                return None
        return "no kept alone"

    def n_kept_alone_out(self, h, t, i, m):
        return self._kept_alone(h, self._id(m, "b"), t, i, m.group("due"))

    def n_kept_alone_in(self, h, t, i, m):
        return self._kept_alone(self._id(m, "a"), h, t, i, m.group("due"))

    @staticmethod
    def _vowed(e):  # v4-7: G2's vow, or a promise to come on the player's own word (two-way)
        return e.data.get("vow") or e.data.get("twoway") is not None

    def n_vow_out(self, h, t, i, m):
        b, due = self._id(m, "b"), m.group("due")
        ok = any(cdue(c, c["due"]) == due and plan_verb(c, "them") == f"{m.group('v')} them"
                 for e in self._contract_at(t, i, lambda e: e.actor == h and self._vowed(e))
                 for c in self._clause_of(e, h, b, "come"))
        return None if ok else "no vow"

    def n_vow_in(self, h, t, i, m):
        a, due = self._id(m, "a"), m.group("due")
        ok = any(cdue(c, c["due"]) == due and plan_verb(c, "me") == f"{m.group('v')} me"
                 for e in self._contract_at(t, i, lambda e: e.actor == a and self._vowed(e))
                 for c in self._clause_of(e, a, h, "come"))
        return None if ok else "no vow"

    def _settled(self, kind, by, to, t, i, x=None, due=None, come=False, verb=None, paid=None, still=None):
        """A kept, breach or mended at t by `by` to `to`, of x ("1 food") and naming `due`, against its contract;
        v4-7: `verb`, the verb a promise to come is said with ("meet me"). v4-11, Part B: `paid`, how gives paid
        toward it: "none" (no pays before it), a kept or mended that a give closed ("last": it cites the paid
        receipt) or that handed the rest ("rest"), a breach after a part ("part", leaving `still`)."""
        L = self.log
        for e in L.evs(t, i, (kind,)):
            if e.actor != by or e.data.get("to") != to:
                continue
            rec = L.contracts.get(e.data["contract"])
            c = rec["clauses"][e.data["clause"]] if rec else None
            if c is None or (c["kind"] == "come") != come:
                continue
            if paid is not None:  # v4-11, Part B
                key = (e.data["contract"], e.data["clause"])
                pays = [r for r, _, _ in L.paid.get(key, ()) if r < e.id]
                if kind == "breach":
                    left = L.left(c["terms"], key, before=e.id)
                    if (paid == "part") != bool(pays) or (paid == "part" and side_words(left) != still):
                        continue
                else:
                    by_give = any(L.ev[p].kind == "receipt" and L.ev[p].data.get("why") == "paid" for p in e.parents)
                    if paid != ("last" if by_give else "rest" if pays else "none"):
                        continue
            what = e.data.get("gives") if kind != "breach" else e.data.get("owed")
            if x is not None and side_words(what or {}) != x:
                continue
            if due is not None:
                dues = [c["first_due"]] if kind == "mended" else c["dues"]
                if due not in [cdue(c, d) for d in dues]:
                    continue
            if verb is not None and plan_verb(c, verb.split(" ")[-1]) != verb:
                continue
            return True
        return False

    def n_breach_in(self, h, t, i, m):
        return None if self._settled("breach", self._id(m, "a"), h, t, i, m.group("x"), m.group("due"), paid="none") else "no breach"

    def n_breach_out(self, h, t, i, m):
        return None if self._settled("breach", h, self._id(m, "b"), t, i, m.group("x"), m.group("due"), paid="none") else "no breach"

    def n_breach_come_in(self, h, t, i, m):
        v = f"{m.group('v')} me" if "v" in m.re.groupindex else None  # v4-7
        return None if self._settled("breach", self._id(m, "a"), h, t, i, None, m.group("due"), True, v) else "no breach"

    def n_breach_come_out(self, h, t, i, m):
        return None if self._settled("breach", h, self._id(m, "b"), t, i, None, m.group("due"), True) else "no breach"

    # v4-11, Part B: a give paid toward a debt, and what came of it
    def _paid_at(self, giver, getter, t, i, n=None, g=None):
        """The receipts at t of gives by `giver` to `getter` paid toward a debt (why "paid"), of `n` (its pays) `g`."""
        return [e for e in self.log.evs(t, i, ("receipt",)) if e.actor == giver and e.data.get("to") == getter
                and e.data.get("why") == "paid" and e.data.get("ok") and e.data.get("toward")
                and (g is None or e.data.get("action") == f"give_{g}") and (n is None or e.data.get("pays") == int(n))]

    def _paid_part(self, giver, getter, t, i, m):
        L = self.log
        for e in self._paid_at(giver, getter, t, i, m.group("n"), m.group("g")):
            key = tuple(e.data["toward"])
            terms = L.ev[key[0]].data["clauses"][key[1]]["what"]
            left = L.left(terms, key, before=e.id + 1)
            if left and side_words(terms) == m.group("x") and side_words(left) == m.group("s"):
                self.cov["note:paid_part"] += 1
                return None
        return "no part paid"

    def n_paid_part_out(self, h, t, i, m):
        return self._paid_part(h, self._id(m, "b"), t, i, m)

    def n_paid_part_in(self, h, t, i, m):
        return self._paid_part(self._id(m, "a"), h, t, i, m)

    def _extra(self, giver, getter, t, i, m):
        ok = any(gift_count(e.data, m.group("g")) == int(m.group("n"))
                 for e in self._paid_at(giver, getter, t, i, g=m.group("g")))
        self.cov["note:paid_extra"] += ok
        return None if ok else "no give past a debt"

    def n_extra_out(self, h, t, i, m):
        return self._extra(h, self._id(m, "b"), t, i, m)

    def n_extra_in(self, h, t, i, m):
        return self._extra(self._id(m, "a"), h, t, i, m)

    def n_paid_last_out(self, h, t, i, m):
        return None if self._settled("kept", h, self._id(m, "b"), t, i, m.group("x"), paid="last") else "no last paid"

    def n_paid_last_in(self, h, t, i, m):
        return None if self._settled("kept", self._id(m, "a"), h, t, i, m.group("x"), paid="last") else "no last paid"

    def n_paid_last_late_out(self, h, t, i, m):
        return None if self._settled("mended", h, self._id(m, "b"), t, i, m.group("x"), paid="last") else "no last paid"

    def n_paid_last_late_in(self, h, t, i, m):
        return None if self._settled("mended", self._id(m, "a"), h, t, i, m.group("x"), paid="last") else "no last paid"

    def n_rest_out(self, h, t, i, m):
        return None if self._settled("kept", h, self._id(m, "b"), t, i, m.group("x"), paid="rest") else "no rest"

    def n_rest_in(self, h, t, i, m):
        return None if self._settled("kept", self._id(m, "a"), h, t, i, m.group("x"), paid="rest") else "no rest"

    def n_rest_late_out(self, h, t, i, m):
        return None if self._settled("mended", h, self._id(m, "b"), t, i, m.group("x"), paid="rest") else "no rest"

    def n_rest_late_in(self, h, t, i, m):
        return None if self._settled("mended", self._id(m, "a"), h, t, i, m.group("x"), paid="rest") else "no rest"

    def n_breach_part_out(self, h, t, i, m):
        return None if self._settled("breach", h, self._id(m, "b"), t, i, m.group("x"), m.group("due"), paid="part",
                                     still=m.group("s")) else "no breach after a part"

    def n_breach_part_in(self, h, t, i, m):
        return None if self._settled("breach", self._id(m, "a"), h, t, i, m.group("x"), m.group("due"), paid="part",
                                     still=m.group("s")) else "no breach after a part"

    def n_kept_out(self, h, t, i, m):
        return None if self._settled("kept", h, self._id(m, "b"), t, i, m.group("x"), paid="none") else "no kept"

    def n_kept_in(self, h, t, i, m):
        return None if self._settled("kept", self._id(m, "a"), h, t, i, m.group("x"), paid="none") else "no kept"

    def n_kept_come_out(self, h, t, i, m):
        return None if self._settled("kept", h, self._id(m, "b"), t, i, come=True) else "no kept"

    def n_kept_come_in(self, h, t, i, m):
        return None if self._settled("kept", self._id(m, "a"), h, t, i, come=True) else "no kept"

    def n_mended_out(self, h, t, i, m):
        return None if self._settled("mended", h, self._id(m, "b"), t, i, m.group("x"), paid="none") else "no mend"

    def n_mended_in(self, h, t, i, m):
        return None if self._settled("mended", self._id(m, "a"), h, t, i, m.group("x"), paid="none") else "no mend"

    def n_mended_come_out(self, h, t, i, m):
        return None if self._settled("mended", h, self._id(m, "b"), t, i, come=True) else "no mend"

    def n_mended_come_in(self, h, t, i, m):
        return None if self._settled("mended", self._id(m, "a"), h, t, i, come=True) else "no mend"

    def n_missed(self, h, t, i, m):
        b, x, due = self._id(m, "b"), m.group("x"), m.group("due")
        L = self.log
        for e in L.evs(t, i, ("missed",)):
            rec = L.contracts.get(e.data["contract"])
            c = rec["clauses"][e.data["clause"]] if rec else None
            if e.actor == h and e.data.get("to") == b and e.data.get("due") is not None \
                    and due_words(e.data["due"]) == due and c is not None and side_words(c["what"]) == x:
                return None
        return "no miss"

    def n_missed_owed(self, h, t, i, m):
        b = self._id(m, "b")
        return None if self._find(t, i, ("missed",), lambda e: e.actor == h and e.data.get("to") == b
                                  and e.data.get("due") is None) else "no miss"

    def _offer_words(self, e, mine):
        """(g, w) as the offerer's or the listener's note words them."""
        d = e.data
        if d.get("later"):
            return terms(d["gives"], d["gets"], d["later"])
        return (None if empty(d["gives"]) else side_words(d["gives"])), side_words(d["gets"])

    def _offered(self, offerer, to, t, i, m):
        for e in self.log.evs(t, i, ("offered",)):
            if e.actor != offerer or e.data["with"] != to:
                continue
            g, w = self._offer_words(e, False)
            gd = m.groupdict()
            if (gd.get("g") in (None, g) or g is None) and (gd.get("w") in (None, w) or w is None):
                if gd.get("g") is None and g:  # "asked me for" only where nothing is offered
                    continue
                return None
        return "no offer"

    def n_offered_in(self, h, t, i, m):
        return self._offered(self._id(m, "a"), h, t, i, m)

    def n_offered_out(self, h, t, i, m):
        return self._offered(h, self._id(m, "b"), t, i, m)

    def n_gone(self, h, t, i, m):
        b = self._id(m, "b")
        return None if self._find(t, i, ("deal",), lambda e: e.data.get("from") == h and e.data.get("to") == b
                                  and e.data.get("why") == "gone") else "no gone"

    def n_turned(self, h, t, i, m):
        b = self._id(m, "b")
        return None if self._find(t, i, ("reply", "mind_answer"), lambda e: e.actor == b and (
            e.data.get("with") == h if e.kind == "reply" else True)) else "no answer"

    def n_traded(self, h, t, i, m):
        b = self._id(m, "b")

        def parts(words):
            return sorted(re.split(r", | and ", words))

        def match(e):  # v4: what each side gave, in words, as the deal moved it (a side with things takes any words)
            d = e.data
            if not (d.get("ok") and d.get("move") == "offer" and {d.get("from"), d.get("to")} == {h, b}):
                return False
            gave, got = (d.get("gives"), d.get("gets")) if d.get("from") == h else (d.get("gets"), d.get("gives"))
            for side, said in ((gave or {}, m.group("g")), (got or {}, m.group("w"))):
                w = side_words(side)
                if w is not None and parts(w) != parts(said):
                    return False
            return True
        return None if self._find(t, i, ("deal",), match) else "no trade"

    def note(self, cls, h, line, day, hh, mm, ctx):
        """One note-shaped line: its text against the cause at its own day and time, before the prompt."""
        L, i = self.log, ctx["idx"]
        t = tick_of(day, hh, mm)
        text = line
        key = (cls, h, day, hh, mm, text, i if cls == "core" else None)
        hit = self.cache.get((cls, h, day, hh, mm, text))
        if hit is not None and hit[0] is None and hit[1] <= i:
            return self.ok(cls)
        if t > ctx["tick"]:
            return self.bad(cls, "after_now", line, ctx, f"day {day} {hh:02d}:{mm:02d} after the prompt's tick")
        for rx, fn in self.notes:
            mm_ = rx.match(text)
            if mm_:
                self.cov[f"{cls}/{fn.__name__[2:]}"] += 1
                if "due" in rx.groupindex and PLANNED.match(mm_.group("due") or ""):
                    self.cov[f"{cls}/planned"] += 1  # v4-4: a line of a promise with a place or a time of day
                if "due" in rx.groupindex and TW_SHAPE.search(mm_.group("due") or ""):
                    self.cov[f"{cls}/tw"] += 1  # v4-7: a two-way clause's clock hour or home
                why = fn(h, t, i, mm_)
                if why is None:
                    self.cache[(cls, h, day, hh, mm, text)] = (None, i)
                    return self.ok(cls)
                # wrong day or time? the same note's cause on another day, or later than the prompt
                for d2 in range(-4, 5):
                    if d2 and 0 <= t + d2 * TPD <= ctx["tick"] and fn(h, t + d2 * TPD, i, mm_) is None:
                        return self.bad(cls, "wrong_day", line, ctx, f"{why}; its cause is on day {day + d2}")
                if fn(h, t, 10 ** 12, mm_) is None:
                    return self.bad(cls, "cause_after_prompt", line, ctx, why)
                return self.bad(cls, why.split(":")[0].replace(",", "").replace(" ", "_") if why.startswith(("claim", "never met"))
                                else "no_cause", line, ctx, why)
        return self.bad(cls, "unparsed", line, ctx)

    # ---------------------------------------------------------------- v3: the shape census
    def shape_of(self, s):
        s = re.sub(r'"[^"\n]*"', '"Q"', s)
        s = re.sub(r"(set out to do): [^.]*", r"\1: G", s)  # a goal, in the mind's own words
        s = self._nm_rx.sub("N", s)
        s = re.sub(r"\d+", "9", s)
        s = re.sub(rf"\b9 {GOODS}\b", "9 X", s)
        s = re.sub(r"9 X(?:, 9 X)*(?:,? and 9 X)", "9 X+", s)
        s = re.sub(r"N(?: \(#9\))? \([\w ,]+?\)(?:, N(?: \(#9\))? \([\w ,]+?\))*", "P+", s)
        s = re.sub(r"(?:N )?#9 \([\w ,]+?\)(?:, (?:N )?#9 \([\w ,]+?\))*", "P+", s)
        s = re.sub(r"N(?: \(#9\))?(?:, N(?: \(#9\))?)*(?:,? and N(?: \(#9\))?)", "N+", s)
        return s

    def census(self, where, text, ctx, sentences=False):
        if sentences:
            masked = re.sub(r'"[^"\n]*"', lambda m: "\x00" * len(m.group(0)), text)
            cuts = [0] + [m.end() for m in re.finditer(r'(?<=[.!?])\s+(?=[A-Z"(\x00])', masked)] + [len(text)]
            parts = [text[a:b].strip() for a, b in zip(cuts, cuts[1:])]
        else:
            parts = [text.strip()]
        for part in parts:
            if not part:
                continue
            k = (where, self.shape_of(part))
            self.shapes[k] += 1
            if k not in self.shape_sample:
                self.shape_sample[k] = {"agent": ctx["agent"], "kind": ctx["kind"], "tick": ctx["tick"],
                                        "idx": ctx["idx"], "text": part[:400]}

    # ---------------------------------------------------------------- the prompt
    def check(self, prompt, agent, kind, tick, idx):
        self.log.sync(idx)
        ctx = {"agent": agent, "kind": kind, "tick": tick, "idx": idx, "prompt": prompt}
        L = self.log
        secs = {}
        for sec in re.split(r"\n\n(?=# )", prompt):
            head, _, body = sec.partition("\n")
            secs.setdefault(head, []).append(body)
        nowh = next((h for h in secs if h.startswith("# Now")), None)
        now = re.match(r"^Day (\d+), (\d\d):(\d\d)\.", secs[nowh][0]) if nowh else None
        if now:
            nd = int(now.group(1))
            if tick_of(nd, int(now.group(2)), int(now.group(3))) == tick:
                self.ok("now")
            else:
                self.bad("now", "clock", now.group(0), ctx, f"built at tick {tick} ({tick // TPD + 1} {hm(tick)})")
        else:
            nd = tick // TPD + 1
        self.days_rules(agent, secs, nd, ctx)  # remembered days: its reads; then the sections as the reads below know them
        if L.days:
            secs = self.days_back(agent, kind, secs, nd, idx, tick)
        dup = (agent, tick)
        if OWN["on"] and L.promising and kind == "answer" and (dup, "promises?") not in self.seen:
            self.seen.add((dup, "promises?"))
            self.promise_presence(agent, "# My promises" in secs, ctx)
        for head, bodies in secs.items():  # v3: the census (heads; SCHEMA kind lines; Now; How you act)
            self.census("head", head, ctx)
            for body in bodies:
                if not head.startswith("# "):
                    for ln in (head + "\n" + body).split("\n"):
                        if ln.startswith("For kind="):
                            self.census("schema", ln, ctx)
                elif head.startswith("# Now"):
                    for ln in body.split("\n"):
                        self.census("now", ln, ctx, sentences=True)
                elif head == "# How you act":
                    for ln in body.split("\n"):
                        self.census("act", ln, ctx)
        block = set()
        if kind == "answer" and (dup, "own?") not in self.seen:  # v3f, record-lines (a): once an answer
            self.seen.add((dup, "own?"))
            block = self.own_check(agent, secs, ctx)
            self.seen.add((dup, "own_block", frozenset(block)))
        elif kind == "answer":
            block = next((x[2] for x in self.seen if isinstance(x, tuple) and len(x) == 3 and x[0] == dup
                          and x[1] == "own_block"), set())
        for head, bodies in secs.items():
            for body in bodies:
                if head in ("# Today", "# Earlier"):
                    for line in body.split("\n"):
                        if not line:
                            continue
                        if line in block and (head == "# Earlier" or L.own_today):
                            continue  # v3f: read whole by own_check (3a: Today's own lines too)
                        if (dup, head, line) in self.seen:
                            continue
                        self.seen.add((dup, head, line))
                        m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*)$", line)
                        if not m:
                            self.bad("note", "unparsed", line, ctx)
                            continue
                        day = int(m.group(1)) if m.group(1) else nd
                        if head == "# Earlier" and not m.group(1):
                            self.bad("note", "earlier_undated", line, ctx)
                            continue
                        self.note("note", agent, m.group(4), day, int(m.group(2)), int(m.group(3)), ctx)
                elif head == "# Core memories":
                    if (dup, head, "outcome", body) not in self.seen:
                        self.seen.add((dup, head, "outcome", body))
                        self.core_outcomes(agent, body, ctx)
                    for line in body.split("\n"):
                        line = CORE_OUT.sub("", line)
                        if not line or (dup, head, line) in self.seen:
                            continue
                        self.seen.add((dup, head, line))
                        m = re.match(r"^- day (\d+) (\d\d):(\d\d) (.*)$", line)
                        if m:
                            self.note("core", agent, m.group(4), int(m.group(1)), int(m.group(2)), int(m.group(3)), ctx)
                        elif re.match(r"^- \d{1,2}:\d\d\b", line):
                            self.bad("core", "undated", line, ctx)
                        else:
                            self.note_info("core_not_timed", line, ctx)
                elif head == "# What I've been told":
                    for line in body.split("\n"):
                        if line and (dup, head, line) not in self.seen:
                            self.seen.add((dup, head, line))
                            self.told_line(agent, line, ctx)
                elif head == "# What I believe":
                    for line in body.split("\n"):
                        if line and (dup, head, line) not in self.seen:
                            self.seen.add((dup, head, line))
                            self.belief(agent, line, ctx)
                elif head == "# People I know":
                    for line in body.split("\n"):
                        if line and (dup, head, line) not in self.seen:
                            self.seen.add((dup, head, line))
                            self.relnote(agent, line, ctx)
                elif head == "# My promises":  # v3e, own-promises: read whole (its order and count are facts)
                    if (dup, head, body) not in self.seen:
                        self.seen.add((dup, head, body))
                        self.promises(agent, body, ctx)
                elif head.startswith("# Now"):
                    self.living(agent, body, ctx)  # v3o
                    if kind in ("turn", "dawn"):
                        self.life(agent, kind, body, ctx)  # v3p
                    self.tail(agent, kind, body, ctx)
                elif head == "# What I am waiting for":  # v3p: read whole
                    if (dup, head, body) not in self.seen:
                        self.seen.add((dup, head, body))
                        self.waiting(agent, body, ctx)
                elif head == "# What I mean to do":  # v4-7-wants: read whole
                    if (dup, head, kind, body) not in self.seen:
                        self.seen.add((dup, head, kind, body))
                        self.meaning(agent, kind, body, ctx)
                elif head == "# How you act":
                    self.fields(agent, kind, body, ctx, secs[nowh][0] if nowh else "")
                elif head == "# How I feel":  # living-3: read whole
                    if (dup, head, kind, body) not in self.seen:
                        self.seen.add((dup, head, kind, body))
                        self.feel(agent, kind, body, ctx, secs)
                elif head.startswith("# Lately with "):  # v4-10: read whole
                    if (dup, head, body) not in self.seen:
                        self.seen.add((dup, head, body))
                        self.lately(agent, head, body, ctx)
        if (dup, "lately?", kind) not in self.seen:  # v4-10: an answer to someone carries its lines with them
            self.seen.add((dup, "lately?", kind))
            self.lately_presence(agent, kind, secs, ctx)
        if (dup, "feel?", kind) not in self.seen:  # living-3: who carries the section
            self.seen.add((dup, "feel?", kind))
            self.feel_presence(agent, kind, "# How I feel" in secs, ctx)
        if (dup, "aims?", kind) not in self.seen:  # v4-7-wants: who carries the section (the first prompt of a call)
            self.seen.add((dup, "aims?", kind))
            self.aims_presence(agent, kind, "# What I mean to do" in secs, ctx)

    # ---------------------------------------------------------------- make work real (v3o)
    def living(self, h, body, ctx):
        """The sentence that tells a villager it lives by what its source gives, against the log (see v3o above)."""
        L = self.log
        found = list(WORK_RX.finditer(body))
        mine = L.lives_by(L.role.get(h)) if L.work else None
        if not found and not (mine and "Your family:" in body):
            return
        key = (h, ctx["tick"], "living", tuple(m.group(0) for m in found), bool(WAGE_RX.search(body)))
        if key in self.seen:
            return
        self.seen.add(key)
        if mine is None:
            for m in found:
                self.bad("work", "not_its_living", m.group(0), ctx, f"a {L.role.get(h)} lives by no source")
            return
        kind, row = mine
        if len(found) != 1:
            return self.bad("work", "missing" if not found else "twice", body[:200], ctx,
                            f"a {L.role[h]} is told its living once")
        if WAGE_RX.search(body):
            self.bad("work", "wage", WAGE_RX.search(body).group(0), ctx, f"a {L.role[h]} earns no wage")
        m = found[0]
        good, price = row["good"], L.gprice.get(row["good"])
        was = L.gprice_was.get(good)
        prices = {price} | ({was[1]} if was and was[0] == ctx["tick"] else set())  # a step inside the prompt's tick
        paces = L.paces(h, row["effort"])
        why = ("the doing words" if m.group("doing") != WORK_SAYS.get(kind) else
               f"the place is {row['place']}" if m.group("place") != row["place"] else
               f"it gives {good_count(good, row['gives'])}" if m.group("w") != good_count(good, row["gives"]) else
               f"the price in force is {sorted(prices)}" if int(m.group("p")) not in prices else
               f"its paces are {sorted(paces)}" if m.group("every") not in paces else None)
        if why is None:
            self.ok("work")
            self.cov["work/living"] += 1
        else:
            self.bad("work", "living", m.group(0), ctx, why)

    # ---------------------------------------------------------------- living-1 (v3p)
    def life_alive(self, h):
        cfg = self.log.living
        return cfg is not None and (cfg["who"] == "all" or h in cfg["who"]) and h not in self.log.held

    def life_waits(self, h):
        """The lines of "# What I am waiting for" as the log has them, in this file's own words."""
        L = self.log
        return ["- " + (f"when I see {L.names[x['who']]}" if x["when"] == "see" else LIFE_WAIT[x["when"]])
                + (": " + x["do"] if x["do"] else "") for x in L.waits.get(h, [])]

    def wanter(self, h):
        """v4-7-wants: whether h's turns come from what it holds (triggers "wants", alive, not held)."""
        return self.life_alive(h) and self.log.living["triggers"] == "wants"

    def aim_lines(self, h, t):
        """v4-7-wants: "# What I mean to do" as the log has it at tick t, in this file's own words."""
        return [f"- {self.log.names[x['who']]}: {x['do']} (set {feel_when(x['since'], t)})" for x in self.log.aims.get(h, [])]

    def meaning(self, h, kind, body, ctx):
        self.cov["aims/block"] += 1
        want = self.aim_lines(h, ctx["tick"]) if kind in ("turn", "answer") and self.wanter(h) else []
        if body.split("\n") == want:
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
            listed = re.search(rf"{re.escape(m.group('s'))} \(", here) is not None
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
            if re.search(rf"{re.escape(m9.group('s'))} \(", here) is None and here.count("(") < 12:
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

    def promise_turn(self, h, why, ctx):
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

    def waiting(self, h, body, ctx):
        self.cov["life/waits"] += 1
        want = self.life_waits(h) if self.life_alive(h) and self.log.living["triggers"] in LIFE_SELF else []
        if body.split("\n") == want:
            return self.ok("life")
        self.bad("life", "waits", body[:300], ctx, f"log: {want}")

    def life_said(self, h, o, ctx):
        """What the log holds between h and o before the prompt, as a turn says it to h, sentence by sentence."""
        L, i, t, n = self.log, ctx["idx"], ctx["tick"], self.log.names[o]

        def hand(by, to):
            return [f"{side_words(c['what'])} " + ("when you next meet" if c.get("owed") else cdue(c, c["due"], t))
                    for c in self.open_hand(by, to, i)]

        def come(by, to):
            return [cdue(c, c["due"], t) for cid, rec in L.contracts.items() if cid < i for c in rec["clauses"]
                    if c["by"] == by and c["to"] == to and c["state"] == "open" and c["kind"] == "come"]
        out = [f"{n} owes you {x}." for x in hand(o, h)] + [f"You owe {n} {x}." for x in hand(h, o)]
        out += [f"{n} promised to come and find you {x}." for x in come(o, h)]
        out += [f"You promised to come and find {n} {x}." for x in come(h, o)]
        for b in self.unmended(o, h, i)[-2:]:
            owed = L.ev[b].data.get("owed")
            out.append(self.unpaid_said(n, L.ev[b].data, L.still_owed(b), False) + "." if owed else
                       f"{n} promised to come and find you, and did not.")
        for b in self.unmended(h, o, i)[-2:]:
            owed = L.ev[b].data.get("owed")
            out.append(self.unpaid_said(n, L.ev[b].data, L.still_owed(b), True) + "." if owed else
                       f"You promised to come and find {n}, and did not.")
        return out or [f"Open promises between you and {n}: none."]

    def unpaid_said(self, n, d, left, mine):
        """v4-11, Part B (sim_living._unpaid_said): a promise of goods not handed over (`d`: a breach's or a clause's
        contract and clause), as said to one of its sides: what it promised, and what is still owed where gives paid
        part of it."""
        terms = self.log.ev[d["contract"]].data["clauses"][d["clause"]]["what"]
        full = left == {k: v for k, v in terms.items() if v}
        if mine:
            return f"You promised {n} {side_words(terms)} and have not handed it over" if full else \
                f"You promised {n} {side_words(terms)} and still owe them {side_words(left)} of it"
        return f"{n} promised you {side_words(terms)} and has not handed it over" if full else \
            f"{n} promised you {side_words(terms)} and still owes you {side_words(left)} of it"

    def life_owes(self, o, h, i):
        """Whether the log has o owing h goods under an open clause, or a word broken to h and not made good."""
        return bool(self.open_hand(o, h, i) or self.unmended(o, h, i))

    # ---------------------------------------------------------------- living-3 (v3p-living-4)
    def feeler(self, h):
        cfg = self.log.living
        return bool(cfg and cfg.get("feel") and (cfg["who"] == "all" or h in cfg["who"]))

    # ---------------------------------------------------------------- v4-4-core: what came of a remembered promise
    def core_expected(self, h, refs, i, t):
        """The engine's "What came of it" for a core line's clauses, re-derived from the log before event i at tick t;
        None where a clause can't be read here (goods with things)."""
        L, out = self.log, []
        for cid, k in refs:
            rec = L.contracts.get(cid)
            if rec is None:
                return "(a contract the log lacks)"
            c = rec["clauses"][k]
            mine = c["by"] == h
            b = "I" if mine else L.names[c["by"]]
            to = "me" if c["to"] == h else L.names[c["to"]]
            what = side_words(c["what"])
            if c["kind"] != "come" and what is None:
                return None
            if c["state"] == "done":
                e = L.ev[c["event"]]
                if c["kind"] == "come":
                    vow = "as I promised" if mine else "as promised"
                    out.append((f"{b} waited for {to} {vow}" if e.data.get("alone") else f"{b} came {vow}")
                               + f" {core_at(e.tick)}")
                else:
                    verb = "paid" if {x for x, v in c["what"].items() if v} == {"coin"} else "handed"
                    out.append(f"{b} {verb} {to} the {what} {core_at(e.tick)}")
            elif c["state"] == "broken":
                m = L.mended.get(c["event"])
                if m is not None and m < i:
                    out.append(f"{b} broke this promise, then made good {core_at(L.ev[m].tick)}")
                else:
                    out.append(f"{b} broke this promise {core_at(L.ev[c['event']].tick)} and "
                               + ("have" if mine else "has") + " not made good")
            elif any(x["state"] == "broken" for j, x in enumerate(rec["clauses"]) if j != k):
                out.append("that promise no longer stands")
            else:
                if c.get("owed"):
                    when = "when we next meet"
                else:
                    when = cdue(c, c["due"], t)
                if c["kind"] == "come":
                    verb = f"meet {to}" if "place" in c else f"come and find {to}" if not mine else f"go and find {to}"
                elif "at" in c:
                    verb = f"bring {to} {what}"
                else:
                    out.append(f"I still owe {to} {what} {when}" if mine else f"{b} still owes me {what} {when}")
                    continue
                out.append(f"{b} {'have' if mine else 'has'} still to {verb} {when}")
        return "; ".join(out) + "." if out else ""

    def core_outcomes(self, h, body, ctx):
        """Each shown core line's outcome clause against the log (the line's refs from the holder's `sleep` events)."""
        L, i, t = self.log, ctx["idx"], ctx["tick"]
        lines = [x for x in body.split("\n") if x]
        refs = L.core_refs.get(h, [])
        if len(lines) > len(refs):
            if any(CORE_OUT.search(x) for x in lines):
                return self.bad("core", "outcome_lines", lines[0][:200], ctx, f"{len(lines)} lines, {len(refs)} in the log")
            return
        for line, r in zip(lines, refs[len(refs) - len(lines):]):
            m = CORE_OUT.search(line)
            self.cov["core/outcome_read"] += 1
            if not r:
                if m:
                    self.bad("core", "outcome_stray", line[:300], ctx, "the line speaks of no promise")
                continue
            want = self.core_expected(h, r, i, t)
            if want is None:
                self.cov["core/outcome_unread"] += 1
                continue
            if m is None:
                self.bad("core", "outcome_missing", line[:300], ctx, f"log: {want}")
            elif m.group(1) != want:
                self.bad("core", "outcome", line[:300], ctx, f"log: {want}")
            else:
                self.cov["core/outcome"] += 1
                self.ok("core")

    def dawn_about(self, h, i):
        """v4-4-core: the people a dawn's "# How I feel" speaks of (SimLiving._dawn_about), from the log."""
        last = {}
        for e in self.log.feels.get(h, ()):
            if e.id < i and e.data["who"] is not None and e.data["why"] in FEEL_MOOD_WHYS:
                last[e.data["who"]] = e.tick
        return [w for w, _ in sorted(last.items(), key=lambda kv: (-kv[1], kv[0]))][:DAWN_ABOUT]

    def feel_presence(self, h, kind, has, ctx):
        want = kind in ("turn", "dawn", "answer") and self.feeler(h)
        self.cov["feel/presence"] += 1
        if has and not want:
            return self.bad("feel", "stray", "# How I feel", ctx, f"kind {kind}")
        if want and not has:
            return self.bad("feel", "missing", "# How I feel", ctx, f"kind {kind}")
        if want:
            self.ok("feel")

    def feel_sum(self, h, field, who, i):
        moves = [e for e in self.log.feels.get(h, ()) if e.id < i and e.data["feel"] == field
                 and (field == "mood" or e.data["who"] == who)]
        return sum(e.data["by"] for e in moves) if moves else None

    def feel(self, h, kind, body, ctx, secs):
        """ "# How I feel", read whole against the log's feeling moves before the prompt (see v3p-living-4 above);
        v4-4-core: a dawn's blocks one by one, each as a turn's about its person, then the mood line."""
        lines = body.split("\n")
        if kind == "dawn" and self.feeler(h) and dawn_about_on():  # v4-6: only where the checkout has #237's dawn
            want = [self.log.names[w] for w in self.dawn_about(h, ctx["idx"])]
            got, blocks, j = [], [], 0
            while j < len(lines) and lines[j].startswith("About "):
                n = 2 if j + 1 < len(lines) and lines[j + 1].startswith("Why: ") else 1
                blocks.append(lines[j:j + n])
                mm = re.match(rf"^About (?P<x>{self.NM}): ", lines[j])
                got.append(mm.group("x") if mm else lines[j][:40])
                j += n
            self.cov["feel/dawn_about"] += 1
            if got != want:
                return self.bad("feel", "dawn_about", " | ".join(got)[:200], ctx, f"log: {want}")
            mood = lines[j:]
            for bl in blocks:
                if not self.feel_one(h, "dawn", bl + mood, ctx, secs):
                    return
            if not blocks:
                return self.feel_one(h, "dawn", mood, ctx, secs)
            return
        return self.feel_one(h, kind, body.split("\n"), ctx, secs)

    def feel_one(self, h, kind, lines, ctx, secs):
        L, i, t, N = self.log, ctx["idx"], ctx["tick"], self.NM
        if not self.feeler(h):
            return self.bad("feel", "stray", lines[0][:160], ctx)
        now = "\n".join(b for hd, bs in secs.items() if hd.startswith("# Now") for b in bs)
        if kind == "answer":
            m = re.search(rf"(?:^| )(?P<s>{N})(?: said to you: \"| offers you | asks you )", now)
            want = m.group("s") if m else None
            if want is None:
                self.cov["feel/about_unread"] += 1
                want = re.match(rf"^About (?P<x>{N}): ", lines[0]).group("x") if re.match(rf"^About (?P<x>{N}): ", lines[0]) else None
        else:
            m = re.search(r"\nWhy it is your turn: (.*)\n", "\n" + now + "\n")
            mw = re.search(N, m.group(1)) if m else None
            want = mw.group(0) if mw else None
        ab = re.match(rf"^About (?P<x>{N}): (?P<rest>.+)$", lines[0])
        if ab is None and lines[0].startswith("About "):
            return self.bad("feel", "unparsed", lines[0][:200], ctx)
        if kind in ("answer", "turn") and (ab.group("x") if ab else None) != want:
            self.cov["feel/about_who"] += 1
            return self.bad("feel", "about_who", lines[0][:200], ctx, f"the call is about {want}")
        rest = lines[1:] if ab else lines
        if ab:
            x = L.ids[ab.group("x")]
            self.cov["feel/about"] += 1
            words = ab.group("rest")
            trust = self.feel_sum(h, "trust", x, i)
            known = self.feel_sum(h, "known", x, i) or 0
            tail = " " + feel_trust(trust) + " " + feel_known(known)
            if not words.endswith(tail):
                return self.bad("feel", "about", lines[0][:200], ctx, f"log: trust {trust}, known {known}")
            warm = words[:-len(tail)]
            ppl = "\n".join(b for b in secs.get("# People I know", []))
            pm = re.search(rf"^- {re.escape(ab.group('x'))}(?: \(#\d+\))?: affinity (?P<a>-?\d+)", ppl, re.M)
            live_aff = (self.live.state["agents"][h]["relationships"].get(str(x), {}).get("affinity", 0)
                        if self.live is not None else None)  # v4-5
            if pm is None and live_aff is None:
                self.cov["feel/warmth_unread"] += 1
            elif pm is None and warm != feel_warmth(live_aff):
                return self.bad("feel", "warmth", lines[0][:200], ctx, f"affinity {live_aff} (state)")
            elif pm is None:
                self.cov["feel/warmth_state"] += 1
            elif warm != feel_warmth(int(pm.group("a"))):
                return self.bad("feel", "warmth", lines[0][:200], ctx, f"affinity {pm.group('a')}")
            # the causes: the latest two mood-moving moves about x, one per cited event
            cs = []
            for e in L.feels.get(h, ()):
                if e.id < i and e.data["who"] == x and e.data["why"] in FEEL_MOOD_WHYS:
                    if not cs or cs[-1].parents != e.parents:
                        cs.append(e)
            cs = cs[-2:]
            why = rest[0] if rest and rest[0].startswith("Why: ") else None
            if why is not None:
                rest = rest[1:]
            self.cov["feel/causes"] += 1
            if not cs:
                if why is not None:
                    return self.bad("feel", "causes", why[:200], ctx, "the log moved nothing about them")
            else:
                if why is None:
                    return self.bad("feel", "causes", "(no Why line)", ctx, f"log: {[e.data['why'] for e in cs]}")
                text = why[len("Why: "):]
                for k, e in enumerate(cs):
                    pat = FEEL_CAUSE[e.data["why"]].format(w=re.escape(ab.group("x")))
                    end = r"\.$" if k == len(cs) - 1 else "; "
                    mm = re.match(rf"^{pat} \((?P<when>today at \d\d:\d\d|yesterday|on Day \d+)\){end}", text)
                    if not mm:
                        return self.bad("feel", "causes", why[:300], ctx,
                                        f"log: {[(e.data['why'], feel_when(e.tick, t)) for e in cs]}")
                    if mm.group("when") != feel_when(e.tick, t):
                        return self.bad("feel", "cause_when", why[:300], ctx, f"moved at {feel_when(e.tick, t)}")
                    bad = self.feel_detail(e, mm.groupdict().get("x"), x, h)
                    if bad:
                        return self.bad("feel", "cause_detail", why[:300], ctx, bad)
                    text = text[mm.end():]
        if len(rest) != 1 or rest[0] != feel_mood(self.feel_sum(h, "mood", None, i) or 0):
            self.cov["feel/mood"] += 1
            return self.bad("feel", "mood", "\n".join(rest)[:200], ctx, f"log: mood {self.feel_sum(h, 'mood', None, i)}")
        self.cov["feel/mood"] += 1
        self.ok("feel")
        return True

    def feel_detail(self, mv, x, who, h):
        """A cause's detail against the event its move cites; None where it holds (or where nothing can be read)."""
        L = self.log
        if not mv.parents:
            return "a cause with no event"
        e = L.ev[mv.parents[0]]
        w = mv.data["why"]
        if w == "gift" and e.kind == "receipt" and e.data.get("action") in ("give_food", "give_coin"):
            good = "food" if e.data["action"] == "give_food" else "coin"
            n = gift_count(e.data, good)  # v4-11, Part B: the gift in a paid give is what was past the debt
            return None if x == f"{n} {good}" else f"handed {n} {good} as a gift"
        if w in ("repaid", "came", "came_late") and e.kind not in ("kept", "mended"):
            return f"cites a {e.kind}"
        if w in ("let_down", "no_show") and e.kind != "breach":
            return f"cites a {e.kind}"
        if w in ("repaid", "came", "came_late", "let_down", "no_show") and (e.actor != who or e.data.get("to") != h):
            return "another pair's promise"
        if w == "repaid":
            return None if side_words(e.data.get("gives") or {}) == x else f"gives {side_words(e.data.get('gives') or {})}"
        if w == "let_down":
            return None if side_words(e.data.get("owed") or {}) == x else f"owed {side_words(e.data.get('owed') or {})}"
        if w == "gift" and e.kind == "receipt" and e.data.get("action") == "offer" and e.data.get("why") == "gave":
            deal = next((L.ev[p] for p in e.parents if L.ev[p].kind == "deal"), None)  # v4-5: a keyed offer's goods
            if deal is None:
                self.cov["feel/detail_unread"] += 1
                return None
            if e.actor != who or e.data.get("to") != h:
                return "another pair's gift"
            self.cov["feel/detail_offer"] += 1
            return None if side_words(deal.data.get("gives") or {}) == x else f"gave {side_words(deal.data.get('gives') or {})}"
        if w == "gift":
            self.cov["feel/detail_unread"] += 1
        return None

    def feel_gate(self, h, body, ctx):
        """An answer's plain-talk tail (living-3's gate), and the converse (see v3p-living-4 above)."""
        L, i, t, N = self.log, ctx["idx"], ctx["tick"], self.NM
        if not (L.living and L.living.get("feel")) and not (L.talk_hands and plain_all()):
            if FEEL_NOTHING in body:
                return self.bad("feel", "gate_unread", FEEL_NOTHING, ctx, "a world without feel")
            return
        m = re.search(rf"(?:^| )(?P<s>{N}) said to you: \"(?P<q>.*?)\"(?:, and |\.)", body, re.S)
        if not m:
            if FEEL_NOTHING in body:
                return self.bad("feel", "gate_unread", FEEL_NOTHING, ctx, "no line answered")
            return
        sp, q = L.ids[m.group("s")], m.group("q")
        lines = [e for e in (L.ev[j] for j in L.party.get(sp, ()) if j < i) if e.kind == "said"
                 and e.data.get("with") == h and e.tick >= t - 2 * LIFE_OCCASION
                 and e.data.get("text", "").replace('"', "'")[:len(q)] == q]
        plain = [e for e in lines if any(r.id < i and r.actor == h and (r.data.get("read") or {}).get("act") in FEEL_PLAIN
                                         for r in L.hands.get(e.id, ()))]
        self.cov["feel/gate"] += 1
        if FEEL_NOTHING in body:
            self.cov["feel/gate_on"] += 1
            if not plain:
                return self.bad("feel", "gate_unread", m.group(0)[:200], ctx, "no plain reading of that line before it")
            mid = body.split(" You answer them now.", 1)[1].split(" " + FEEL_NOTHING, 1)[0] if " You answer them now." in body else None
            if mid is None:
                return self.bad("feel", "gate_extra", FEEL_NOTHING, ctx, "no 'You answer them now.'")
            n = re.escape(m.group("s"))
            forms = (rf"{n} owes you .+?\.", rf"You owe {n} .+?\.", rf"{n} promised to come and find you .+?\.",
                     rf"You promised to come and find {n} .+?\.", rf"{n} promised you .+? and has not handed it over\.",
                     rf"{n} promised you .+? and still owes you .+? of it\.", rf"You promised {n} .+? and still owe them .+? of it\.",
                     rf"{n} promised to come and find you, and did not\.", rf"You promised {n} .+? and have not handed it over\.",
                     rf"You promised to come and find {n}, and did not\.", rf"Open promises between you and {n}: none\.")
            if not re.fullmatch(rf"(?: (?:{'|'.join(forms)}))*", mid):
                return self.bad("feel", "gate_extra", mid[:300], ctx)
            return self.ok("feel")
        if plain and (self.feeler(h) or plain_all()) and len(lines) == 1 and L.talk_hands:
            return self.bad("feel", "gate_missing", m.group(0)[:200], ctx, f"plain reading of {lines[0].id}")

    def life(self, h, kind, body, ctx):
        """A life call's "# Now": who may be asked, why it is its turn, and the ledger it is told (see v3p above)."""
        L, i, t, N = self.log, ctx["idx"], ctx["tick"], self.NM
        if (h, t, "life", kind, body) in self.seen:
            return
        self.seen.add((h, t, "life", kind, body))
        cfg = L.living
        if cfg is None:
            return self.bad("life", "no_stake", body[:160], ctx)
        alive = self.life_alive(h)
        self_set = alive and cfg["triggers"] in LIFE_SELF
        if "prompt" in ctx:  # the section of moments is there where the log has some, and only there
            has = "\n\n# What I am waiting for\n" in ctx["prompt"]
            want = bool(self_set and L.waits.get(h))
            if want and not has:
                self.bad("life", "waits_missing", body[:160], ctx, f"log: {self.life_waits(h)}")
            elif has and not want:
                self.bad("life", "waits", "# What I am waiting for", ctx, "the log has it waiting for nothing")
        lines = body.split("\n")
        if kind == "dawn":
            self.cov["life/dawn"] += 1
            if not self_set:
                return self.bad("life", "dawn_not_self_set", lines[0][:160], ctx)
            if not any(ln.startswith("You just woke.") for ln in lines):
                return self.bad("life", "unparsed", body[-200:], ctx)
            return self.ok("life") if t in L.wakes.get(h, ()) else \
                self.bad("life", "dawn_no_wake", "You just woke.", ctx, f"wakes {L.wakes.get(h, [])[-3:]}")
        a = next((j for j, ln in enumerate(lines) if ln.startswith("Right now: ")), None)
        b = next((j for j, ln in enumerate(lines) if ln.startswith("Why it is your turn: ")), None)
        if a is None or b is None or b < a or b + 1 >= len(lines):
            return self.bad("life", "unparsed", body[-300:], ctx)
        why, menu = lines[b], lines[b + 1]
        here = next((ln for ln in lines[:a] if ln.startswith("Here with you: ")), "")
        awake = [L.ids[m.group(1)] for m in re.finditer(rf"({N}) \((?![^)]*, asleep\))[^)]*\)", here)]
        who = None
        meant = r"(?: \(you meant to: (?P<d>.*)\))?"
        m1 = re.match(rf'^Why it is your turn: (?P<s>{N}) said to you: "(?P<q>.*)"\.$', why)
        m2 = re.match(rf"^Why it is your turn: you set out to find (?P<s>{N}), and you are with them now{meant}\.$", why)
        m3 = re.match(rf"^Why it is your turn: (?P<w>it is noon|it is dusk|you are hungry|your work is done|"
                      rf"(?P<s>{N}) is here with you), a moment you were waiting for{meant}\.$", why)
        m4 = why == "Why it is your turn: time has passed, and it is your turn to decide what to do next."
        where = r"(?P<w>, and (?P=s) is here with you|\. (?P=s) is not here; you could go and find them)\.$"
        m5 = re.match(rf"^Why it is your turn: (?P<s>{N}) promised (?:you (?P<x>.+) and has not handed it over|"
                      rf"you (?P<x2>.+?) and still owes you (?P<left>.+?) of it|"  # v4-11, Part B
                      rf"to come and find you, and did not){where}", why)
        m6 = re.match(rf"^Why it is your turn: you owe (?P<s>{N}) (?P<x>.+), and you do not have it{where}", why)
        m7 = re.match(rf"^Why it is your turn: about (?P<s>{N}), you meant to: (?P<d>.*) \(set (?P<when>today at "
                      rf"\d\d:\d\d|yesterday|on Day \d+)\){where}", why)  # v4-7-wants: what it holds woke it
        m8, imp = None, None
        for kw, pat in FEEL_CAUSE.items():
            mm = re.match(r"^Why it is your turn: " + pat.format(w=rf"(?P<s>{N})") + where, why)
            if mm:
                m8, imp = mm, kw
                break
        m9 = re.match(rf"^Why it is your turn: (?P<s>{N}), whom you (?P<rel>are fond of|like|can't stand|dislike|"
                      r"care about), is here\.$", why)
        need = WANT_NEED.get(why[len("Why it is your turn: "):])
        m11 = re.match(rf"^Why it is your turn: (?P<s>{N}) of your family is hungry and has no food{where}", why)
        m12 = re.match(r"^Why it is your turn: you promised .+, and whether you keep your word is up to you\.$", why)
        if "prompt" in ctx:  # v4-8-wants-c: a promise turn's reply shape asks "keep", with its line, and no other does
            self.cov["life/keep_shape"] += 1
            has, line = '"keep":"yes|no"' in ctx["prompt"], KEEP_LINE in ctx["prompt"]
            if has != line:
                self.bad("life", "keep_line", why[:200], ctx, f"shape {has}, line {line}")
            elif has != bool(m12):
                self.bad("life", "keep_stray" if has else "keep_missing", why[:200], ctx)
            else:
                self.ok("life")
        if "prompt" in ctx:  # aim_on: the sides a wanting turn offers, with their line, each held by the log
            sh = re.search(r'"aim_on":"([^"]*)"', ctx["prompt"])
            aim_ls = [k for k, x in AIMON_LINES.items() if x in ctx["prompt"]]  # aim_comes: whichever line is shown
            line = bool(aim_ls)  # (`lines` is the turn's own, read below: these names are aim_comes')
            if bool(sh) != line or len(aim_ls) > 1:
                self.bad("life", "aimon_line", why[:200], ctx, f"shape {bool(sh)}, line {aim_ls}")
            elif sh:
                self.cov["life/aimon_offered"] += 1
                opts = sh.group(1).split("|")
                if not (L.aim_on and cfg.get("triggers") == "wants"):
                    self.bad("life", "aimon_stray", sh.group(0)[:200], ctx, f"row {L.aim_on}")
                elif opts[-1] != "none" or len(opts) < 2 or len(set(opts)) != len(opts):
                    self.bad("life", "aimon_shape", sh.group(0)[:200], ctx)
                else:
                    aim_kinds = {"comes" if AIMCOMES_SIDE.match(o) else "goods" for o in opts[:-1]}  # aim_comes:
                    aim_want = "both" if len(aim_kinds) == 2 else next(iter(aim_kinds))  # the line for what it offers
                    if aim_ls[0] != aim_want:
                        self.bad("life", "aimon_line", sh.group(0)[:200], ctx, f"line {aim_ls[0]}, offered {aim_want}")
                    for o in opts[:-1]:
                        aim_cm = AIMCOMES_SIDE.match(o)
                        if aim_cm:  # aim_comes: a promise to come between the two, open that way before the prompt
                            w = L.ids.get(aim_cm.group("mine") or aim_cm.group("theirs"))
                            by, to = (h, w) if aim_cm.group("mine") else (w, h)
                            if not L.aim_comes:
                                self.bad("life", "aimcomes_stray", o, ctx, "a promise to come offered without the row")
                            elif w is not None and w != h and self.open_come(by, to, i):
                                self.cov["life/aimcomes_sides"] += 1
                                self.ok("life")
                            else:
                                self.bad("life", "aimcomes_side", o, ctx, "the log holds no open promise to come that way")
                            continue
                        om = AIMON_SIDE.match(o)
                        w = L.ids.get(om.group("mine") or om.group("theirs")) if om else None
                        by, to = (h, w) if om and om.group("mine") else (w, h)
                        held = w is not None and w != h and (bool(self.open_hand(by, to, i)) or any(
                            L.ev[b].data.get("owed") for b in self.unmended(by, to, i)))
                        if held:
                            self.cov["life/aimon_sides"] += 1
                            self.ok("life")
                        else:
                            self.bad("life", "aimon_side", o, ctx, "the log holds no debt of goods that way")
        if not m1 and not alive:
            self.bad("life", "turn_not_living", why[:200], ctx, "an own turn of a body the stake doesn't name, or a held one")
        if m1:
            self.cov["life/spoken"] += 1
            who = L.ids[m1.group("s")]
            said = [x for x in L.spoke.get((who, h), []) if x < i and L.ev[x].data["depth"] < cfg["max_depth"]]
            e = L.ev[said[-1]] if said else None
            if e is None:
                self.bad("life", "spoken_no_line", why[:240], ctx, "no line of theirs that still takes an answer")
            elif e.data["text"] != m1.group("q"):
                self.bad("life", "spoken_quote", why[:240], ctx, f"log: {e.data['text'][:120]!r}")
            elif t - e.tick > LIFE_OCCASION:
                self.bad("life", "spoken_stale", why[:240], ctx, f"said at tick {e.tick}")
            elif e.data["depth"] >= cfg["max_depth"]:
                self.bad("life", "spoken_too_deep", why[:240], ctx, f"depth {e.data['depth']}")
            else:
                self.ok("life")
        elif m2:
            self.cov["life/arrived"] += 1
            who = L.ids[m2.group("s")]
            seeks = [x for x in L.seeks.get(h, []) if x[0] < i]
            if not seeks or seeks[-1][1] != who:
                self.bad("life", "arrived_no_seek", why[:240], ctx, f"seeks {seeks[-2:]}")
            else:
                par = L.ev[seeks[-1][2]].parents
                src = L.ev[par[0]] if par else None
                do = src.data["do"] if src is not None and src.kind == "trigger" \
                    and src.data["when"] not in ("want", "aim") else ""  # v4-7-wants: a want's seek meant nothing said
                self.ok("life") if (m2.group("d") or "") == do else \
                    self.bad("life", "arrived_meant", why[:240], ctx, f"log: {do!r}")
        elif m3:
            self.cov["life/moment"] += 1
            who = L.ids[m3.group("s")] if m3.group("s") else None
            when = "see" if who is not None else LIFE_WHEN[m3.group("w")]
            trs = [e for e in L.evs(t, i, ("trigger",)) if e.actor == h and e.data["when"] != "tension"]
            e = trs[-1] if trs else None
            if e is None:
                self.bad("life", "moment_no_trigger", why[:240], ctx)
            elif (e.data["when"], e.data["who"], e.data["do"]) != (when, who, m3.group("d") or ""):
                self.bad("life", "moment_differs", why[:240], ctx, f"log: {e.data}")
            elif L.fired.get(e.id) is None:
                self.bad("life", "moment_never_set", why[:240], ctx, f"log: {e.data}")
            elif when in LIFE_HOUR and t % TPD < LIFE_HOUR[when]:
                self.bad("life", "moment_early", why[:240], ctx, f"tick {t % TPD} of the day")
            elif cfg["triggers"] not in LIFE_SELF:
                self.bad("life", "moment_not_self_set", why[:240], ctx)
            else:
                self.ok("life")
        elif m5 or m6:  # living-2: a turn the ledger woke it for
            m = m5 or m6
            self.cov["life/tension"] += 1
            who = L.ids[m.group("s")]
            key = f"{'owed' if m5 else 'owing'}:{who}"
            trs = [e for e in L.evs(t, i, ("trigger",)) if e.actor == h and e.data["when"] == "tension"]
            e = trs[-1] if trs else None
            listed = re.search(rf"{re.escape(m.group('s'))} \(", here) is not None
            said_here = m.group("w").startswith(", and")
            if m5:
                broken = self.unmended(who, h, i)
                late = [c for c in self.open_hand(who, h, i) if c.get("owed") or (c["due"] is not None and c["due"] < t)]
                owed = L.ev[broken[-1]].data.get("owed") if broken else None
                # v4-11, Part B (sim_living._unpaid_said): what it promised, and what is still owed where gives paid part
                bd = L.ev[broken[-1]].data if broken else None
                want = {self.unpaid_said(m5.group("s"), bd, L.still_owed(broken[-1]), False) if owed else None} if broken \
                    else {self.unpaid_said(m5.group("s"), {"contract": cid, "clause": k}, c["what"], False)
                          for cid, rec in L.contracts.items() if cid < i for k, c in enumerate(rec["clauses"])
                          if any(c is x for x in late)}
                got = None if not (m5.group("x") or m5.group("x2")) else \
                    f"{m5.group('s')} promised you {m5.group('x')} and has not handed it over" if m5.group("x") else \
                    f"{m5.group('s')} promised you {m5.group('x2')} and still owes you {m5.group('left')} of it"
                backed = bool(broken or late) and got in want
            else:
                mine = [c for c in self.open_hand(h, who, i) if not c.get("owed") and c["due"] is not None
                        and 0 <= c["due"] - t <= cfg.get("soon", -1)]
                carry = re.search(r" You carry (\d+) food(?:,| and) (\d+) coin", "\n".join(lines[:a]))
                has = {"food": int(carry.group(1)), "coin": int(carry.group(2))} if carry else None
                backed = any(f"{side_words(c['what'])} {cdue(c, c['due'], t)}" == m6.group("x") and has is not None
                             and any(has.get(k, 0) < v for k, v in c["what"].items() if k in has) for c in mine)
            earlier = [j for j in L.tensions.get((h, key), []) if j < i and (e is None or j != e.id)]
            if cfg["triggers"] not in ("both", "wants"):  # v4-7-wants: and under wants
                self.bad("life", "tension_not_both", why[:240], ctx, f"triggers {cfg['triggers']}")
            elif e is None or (e.data["who"], e.data.get("key")) != (who, key):
                self.bad("life", "tension_no_trigger", why[:240], ctx, f"log: {e.data if e else None}")
            elif not backed:
                self.bad("life", "tension_not_on_ledger", why[:240], ctx)
            elif earlier and t - L.ev[earlier[-1]].tick < cfg["press"]:
                self.bad("life", "tension_too_soon", why[:240], ctx, f"last at tick {L.ev[earlier[-1]].tick}")
            elif who in L.held and self.live is not None and said_here != (
                    listed or self.live.state["agents"][who]["place"] is not None
                    and self.live.state["agents"][who]["place"] == self.live.state["agents"][h]["place"]
                    or self.live._near(self.live.state["agents"][h], self.live.state["agents"][who])):
                self.bad("life", "tension_where", why[:240], ctx, f"the body is {'not ' if said_here else ''}in reach")
            elif who in awake and not said_here or said_here and not (listed or who in L.held or here.count("(") >= 12):
                self.bad("life", "tension_where", why[:240], ctx, here[:160])
            else:
                self.ok("life")
        elif m12:  # v4-8-wants-c
            who = self.promise_turn(h, why, ctx)
        elif m7 or m8 or m9 or need or m11:  # v4-7-wants
            who = self.want_turn(h, why, here, awake, (m7, m8, imp, m9, need, m11), ctx)
        elif m4:
            self.cov["life/beat"] += 1
            self.ok("life") if cfg["triggers"] == "clock" and t % cfg["beat"] == h % cfg["beat"] else \
                self.bad("life", "beat", why, ctx, f"triggers {cfg['triggers']}, beat {cfg['beat']}")
        else:
            self.bad("life", "unparsed", why[:240], ctx)
        # the ledger, a line a person
        shown, debtors = set(), set()
        for line in lines[a + 1:b]:
            m = re.search(N, line)
            if not m:
                self.bad("debt", "ledger_unparsed", line[:240], ctx)
                continue
            o = L.ids[m.group(0)]
            shown.add(o)
            self.cov["debt/ledger_line"] += 1
            if not L.promising:
                self.bad("debt", "ledger_no_promises", line[:240], ctx)
                continue
            rest = line
            for s in self.life_said(h, o, ctx):
                if s in rest:
                    rest = rest.replace(s, "", 1)
                    self.ok("debt")
                else:
                    self.bad("debt", "ledger_missing", line[:240], ctx, f"log: {s}")
            if rest.strip():
                self.bad("debt", "ledger_extra", line[:240], ctx, f"not in the log: {rest.strip()[:160]}")
            if re.search(r" owes you | promised you .* and has not handed it over\.| promised you .* and still owes you .* of it\.|"
                         r" promised to come and find you, and did not\.", line):  # v4-11: partly paid
                debtors.add(o)
        if L.promising:
            if who is not None and who not in shown:
                self.bad("debt", "ledger_no_line", why[:200], ctx, f"no line for {L.names[who]}")
            for o in awake:
                if alive and o not in shown and self.life_owes(o, h, i):
                    self.bad("debt", "ledger_debtor_unlisted", here[:200], ctx, f"{L.names[o]} owes the holder")
        offered = LIFE_REMIND in menu
        self.cov["life/remind_offered"] += offered
        if offered and not debtors:
            self.bad("life", "remind_no_debt", menu[-200:], ctx, "no line states a debt to the holder")
        elif alive and not offered and any(o in awake for o in debtors):
            self.bad("life", "remind_missing", menu[-200:], ctx, f"debtors here: {sorted(debtors & set(awake))}")
        else:
            self.ok("life")
        settle = LIFE_SETTLE in menu  # living-2
        self.cov["life/settle_offered"] += settle
        if settle and not (alive and cfg.get("settle") and any(
                re.search(rf"You owe {N} |You promised {N} .* and have not handed it over\.|"
                          rf"You promised {N} .* and still owe them .* of it\.", ln) for ln in lines[a + 1:b])):  # v4-11
            self.bad("life", "settle_no_debt", menu[-200:], ctx, "no line states something the holder owes")
        elif settle:
            self.ok("life")

    # ---------------------------------------------------------------- record-lines (v3f)
    def own_expected(self, h, i, tick):
        """The listener's own acts of today and yesterday before event i, newest first: [(tick, words)]."""
        since, out = (tick // TPD - 1) * TPD, []
        for eid, t, text in reversed(self.log.own.get(h, [])):
            if eid >= i:
                continue
            if t < since:
                break
            out.append((t, text))
        return out

    def own_today_expected(self, h, i, tick):
        """3a: own_expected's acts, each with whether it wrote its doer no note and whether its note says it in other
        words: [(tick, words, quiet, worded)]."""
        since, out = (tick // TPD - 1) * TPD, []
        for eid, t, text in reversed(self.log.own.get(h, [])):
            if eid >= i:
                continue
            if t < since:
                break
            out.append((t, text, eid in self.log.own_quiet, eid in self.log.own_worded))
        return out

    @staticmethod
    def own_at(t, tick):
        """3a: the lead a "# Today" line of tick t has in a prompt built at `tick` (a day before today: "day N")."""
        return f"- {hm(t)} " if t // TPD == tick // TPD else f"- day {t // TPD + 1} {hm(t)} "

    def own_today_block(self, h, i, tick, today):
        """3a: the lines "# Earlier" leads with: the acts of yesterday that Today doesn't show (a note-writing act whose
        tick's notes are still in Today, before the fold, is shown there), newest first, up to the cap, then "And N
        more."; and those acts, [(tick, words)]."""
        yday = [(t, text) for t, text, quiet, _ in self.own_today_expected(h, i, tick) if t // TPD != tick // TPD
                and (quiet or not any(x.startswith(self.own_at(t, tick)) for x in today))]
        cap = OWN["cap"]
        return [self.own_line(t, x) for t, x in yday[:cap]] + \
            ([f"- And {len(yday) - cap} more."] if len(yday) > cap else []), yday

    def own_today_check(self, h, secs, ctx):
        """3a (the `memory` stake's `today`): an answer's own acts by their day. Each of today's in "# Today" at its
        time, once, and not in "# Earlier"; "# Earlier" leading with yesterday's that Today doesn't show; Today in time
        order. Returns the lines read here (Earlier's block and Today's own lines), which the note reads skip."""
        i, tick = ctx["idx"], ctx["tick"]
        exp = self.own_today_expected(h, i, tick)
        earlier = [x for b in secs.get("# Earlier", []) for x in b.split("\n") if x]
        today = [x for b in secs.get("# Today", []) for x in b.split("\n") if x]
        block = set()
        self.cov["own/acts"] += len(exp)
        acts = collections.Counter(x for x in exp if x[0] // TPD == tick // TPD)
        mine = {f"- {hm(t)} {text}" for t, text, _, _ in acts}
        for (t, text, quiet, worded), k in sorted(acts.items()):  # k: acts of one tick in the same words
            self.cov["own/today_quiet" if quiet else "own/today_worded" if worded else "own/today"] += k
            line, lead = f"- {hm(t)} {text}", self.own_at(t, tick)
            n = today.count(line)
            if n > k:
                self.bad("own_today", "dup", line, ctx, f"{n} for {k}")
            elif n == k or worded and (n or any(x.startswith(lead) and x not in mine for x in today)):
                self.ok("own_today")
                self.cov["own/today_by_note" if n == 0 else "own/today_line"] += 1
            else:
                self.bad("own_today", "missing", line, ctx, "a no: its own line" if quiet else
                         "its note in other words, or its own line" if worded else "its note, or its own line")
            if n:
                block.add(line)
            if self.own_line(t, text) in earlier:
                self.bad("own_today", "in_earlier", self.own_line(t, text), ctx)
        keys = []
        for x in today:
            m = re.match(r"^- (?:day (\d+) )?(\d\d):(\d\d) ", x)
            if m:
                keys.append((int(m.group(1)) if m.group(1) else tick // TPD + 1, m.group(2), m.group(3)))
        if keys != sorted(keys):
            self.bad("own_today", "order", "\n".join(today)[:400], ctx)
        elif exp:
            self.ok("own_today_order")
        want, yday = self.own_today_block(h, i, tick, today)
        self.cov["own/yesterday"] += len(yday)
        got = earlier[:len(want)]
        for j, w in enumerate(want):
            g = got[j] if j < len(got) else None
            if g == w:
                self.ok("own")
                block.add(g)
                continue
            if w.startswith("- And "):
                self.bad("own", "more_count" if g and re.match(r"^- And \d+ more\.$", g) else "more_missing",
                         g or "(none)", ctx, w)
            elif g in want:
                self.bad("own", "order", g, ctx, f"place {j}: {w}")
            else:
                self.bad("own", "not_shown", w, ctx, f"place {j} holds {g}")
            if g is not None and (g in want or re.match(r"^- And \d+ more\.$", g)):
                block.add(g)
        for g in earlier[len(want):]:
            if g in want:
                self.bad("own", "dup", g, ctx)
            elif re.match(r"^- And \d+ more\.$", g):
                self.bad("own", "more_extra", g, ctx)
        mm = re.match(r"^- And (\d+) more\.$", got[-1]) if got else None
        more, missing = int(mm.group(1)) if mm else 0, []
        for t, text in yday:
            if self.own_line(t, text) in earlier:
                self.ok("own_act_missing")
            else:
                missing.append((t, text))
        for t, text in missing[more:] if more else missing:
            self.bad("own_act_missing", "missing", self.own_line(t, text), ctx)
        return block

    @staticmethod
    def own_line(t, text):
        return f"- day {t // TPD + 1} {hm(t)} {text}"

    # ---------------------------------------------------------------- remembered days (the mind thread)
    @staticmethod
    def days_heads(secs):
        return [hd for hd in secs if hd in DAYS_HEADS or hd.startswith("# Lately with")]

    @staticmethod
    def day_of(word, n, nd):
        """The day (counted from 1) a lead names in a prompt whose clock says Day nd."""
        return nd if word in ("today", "Today") else nd - 1 if word in ("yesterday", "Yesterday") else int(n)

    def days_rules(self, h, secs, nd, ctx):
        """Remembered days: in a world whose `memory` stake has `days`, each lead names its day as the clock line does
        (`days/label`: "Day N" only before yesterday, in a lead, a told line or a core outcome; `days/old_lead`: never
        the stake-less "day N HH:MM"), and "# Earlier" is oldest first, a line with no lead ("And N more.") last
        (`days/order`). Without the stake, no lead says "today" or "yesterday" (`days/stray`)."""
        L, dup = self.log, (h, ctx["tick"])
        for head in self.days_heads(secs):
            for body in secs[head]:
                if (dup, "days", head, body) in self.seen:
                    continue
                self.seen.add((dup, "days", head, body))
                told, keys = head == "# What I've been told", []
                for line in body.split("\n"):
                    if not line:
                        continue
                    m = DAYS_TOLD.match(line) if told else DAYS_NAMED.match(line)
                    if not L.days:
                        if head != "# Core memories" and m and m.group(2) is None:
                            self.bad("days", "stray", line, ctx)
                        continue
                    if not told and DAYS_OLD.match(line):
                        self.bad("days", "old_lead", line, ctx, f"the clock says Day {nd}")
                        continue
                    if m and m.group(2) is not None and int(m.group(2)) >= nd - 1:
                        self.bad("days", "label", line, ctx, f"the clock says Day {nd}")
                    elif m:
                        self.ok("days")
                    out = CORE_OUT.search(line) if head == "# Core memories" else None
                    for a in DAYS_AT.finditer(out.group(1) if out else ""):
                        if a.group(2) is not None and int(a.group(2)) >= nd - 1:
                            self.bad("days", "label", line, ctx, f"an outcome; the clock says Day {nd}")
                        else:
                            self.ok("days")
                    if head == "# Earlier":
                        keys.append((0, self.day_of(m.group(1), m.group(2), nd), m.group(3), m.group(4)) if m
                                    else (1,) if DAYS_MORE.match(line) else None)
                if head == "# Earlier" and L.days:
                    ks = [k for k in keys if k is not None]
                    if ks != sorted(ks):
                        self.bad("days", "order", body[:400], ctx)
                    else:
                        self.ok("days_order")

    def days_back(self, h, kind, secs, nd, idx, tick):
        """Remembered days: the sections as the engine without the stake writes them, so every read after this one
        reads them as before: each lead's day as "day N HH:MM" (a told line's "Day N:", an outcome's "on Day N at"),
        "# Today"'s lines of today with their bare time, and an answer's own acts back at the head of "# Earlier",
        newest first, with "And N more." after them (record-lines (a), as own_check reads them)."""
        out = dict(secs)
        for head in self.days_heads(secs):
            told, bodies = head == "# What I've been told", []
            for body in secs[head]:
                lines = []
                for line in body.split("\n"):
                    m = DAYS_TOLD.match(line) if told else DAYS_NAMED.match(line)
                    if m is not None:
                        d = self.day_of(m.group(1), m.group(2), nd)
                        if told:
                            line = f"- Day {d}: {line[m.end():]}"
                        else:
                            at = f"{m.group(3)}:{m.group(4)}"
                            line = (f"- {at}" if head == "# Today" and d == nd else f"- day {d} {at}") + line[m.end():]
                    o = CORE_OUT.search(line) if head == "# Core memories" else None
                    if o:
                        said = DAYS_AT.sub(lambda a: f"on Day {self.day_of(a.group(1), a.group(2), nd)} at "
                                                     f"{a.group(3)}:{a.group(4)}", o.group(1))
                        line = line[:o.start(1)] + said + line[o.end(1):]
                    lines.append(line)
                bodies.append("\n".join(lines))
            out[head] = bodies
        if kind == "answer" and OWN["acts"] and out.get("# Earlier"):
            lines = [x for b in out["# Earlier"] for x in b.split("\n")]
            left, block = collections.Counter(lines), []
            if self.log.own_today:  # 3a: yesterday's acts that Today doesn't show
                ws = [w for w in self.own_today_block(h, idx, tick, [x for b in out.get("# Today", [])
                                                                       for x in b.split("\n") if x])[0]
                      if not DAYS_MORE.match(w)]
            else:
                ws = [self.own_line(t, x) for t, x in self.own_expected(h, idx, tick)[:OWN["cap"]]]
            for w in ws:
                if left[w] > 0:
                    left[w] -= 1
                    block.append(w)
            more = next((x for x in lines if DAYS_MORE.match(x)), None)
            if more is not None:
                left[more] -= 1
                block.append(more)
            rest = []
            for x in lines:
                if left[x] > 0:
                    left[x] -= 1
                    rest.append(x)
            out["# Earlier"] = ["\n".join(block + rest)]
        return out

    def own_check(self, h, secs, ctx):
        """v3f: an answer's own acts. In a build with record-lines, "# Earlier" leads with exactly the acts, newest
        first, up to the cap, then "And N more." (`own`); in any build, each act is shown somewhere in the prompt or
        counted by "And N more." (`own_act_missing`). Returns the lines read here as the block."""
        if OWN["acts"] and self.log.own_today:  # 3a: by their day
            return self.own_today_check(h, secs, ctx)
        i, tick = ctx["idx"], ctx["tick"]
        exp = self.own_expected(h, i, tick)
        earlier = [x for b in secs.get("# Earlier", []) for x in b.split("\n") if x]
        today = [x for b in secs.get("# Today", []) for x in b.split("\n") if x]
        more, block = 0, set()
        self.cov["own/acts"] += len(exp)
        if OWN["acts"]:
            cap = OWN["cap"]
            want = [self.own_line(t, x) for t, x in exp[:cap]] + ([f"- And {len(exp) - cap} more."] if len(exp) > cap else [])
            got = earlier[:len(want)]
            for j, w in enumerate(want):
                g = got[j] if j < len(got) else None
                if g == w:
                    self.ok("own")
                    block.add(g)
                    continue
                if w.startswith("- And "):
                    self.bad("own", "more_count" if g and re.match(r"^- And \d+ more\.$", g) else "more_missing",
                             g or "(none)", ctx, w)
                elif g in want:
                    self.bad("own", "order", g, ctx, f"place {j}: {w}")
                else:
                    self.bad("own", "not_shown", w, ctx, f"place {j} holds {g}")
                if g is not None and (g in want or re.match(r"^- And \d+ more\.$", g)):
                    block.add(g)
            for g in earlier[len(want):]:
                if g in want:
                    self.bad("own", "dup", g, ctx)
                elif re.match(r"^- And \d+ more\.$", g):
                    self.bad("own", "more_extra", g, ctx)
            if len(exp) > cap:
                self.cov["own/more"] += 1
            mm = re.match(r"^- And (\d+) more\.$", got[-1]) if got else None
            more = int(mm.group(1)) if mm else 0
        missing = []
        for t, text in exp:
            today_line = f"- {hm(t)} {text}" if t // TPD == tick // TPD else self.own_line(t, text)
            if self.own_line(t, text) in earlier or today_line in today:
                self.ok("own_act_missing")
            else:
                missing.append((t, text))
        for t, text in missing[more:] if more else missing:
            self.bad("own_act_missing", "missing", self.own_line(t, text), ctx)
        return block

    # ---------------------------------------------------------------- own-promises (v3e)
    PROMISES_SHOWN = 3

    def promise_items(self, h, i, tick):
        """What the listener `h` owes anyone as the log has it before event i, newest first: open clauses by h (key:
        the contract's id; one contract's clauses soonest due first) and breaches by h with no mend (key: the breach)."""
        L, items = self.log, []
        for cid, rec in L.contracts.items():
            if cid >= i:
                continue
            for k, c in enumerate(rec["clauses"]):
                if c["by"] == h and c["state"] == "open":
                    come = c["kind"] == "come"
                    items.append({"key": cid, "o": (c["due"], k), "kind": "come" if come else "owe", "to": c["to"],
                                  "x": None if come else side_words(c["what"]),
                                  "v": plan_verb(c, "x")[:-2] if come and "at" in c and not c.get("owed") else None,
                                  "dues": {"when we next meet" if c.get("owed") else cdue(c, c["due"], tick)},
                                  "plan": "at" in c and not c.get("owed")})
        for b, (cid, k) in L.breach_of.items():
            e = L.ev[b]
            if b < i and e.actor == h and L.mended.get(b, 10 ** 12) >= i:
                c = L.contracts[cid]["clauses"][k]
                come = c["kind"] == "come"
                paid = any(r < i for r, _, _ in L.paid.get((cid, k), ()))  # v4-11, Part B
                items.append({"key": b, "o": (0, 0), "kind": "broke_come" if come else "broke", "to": e.data["to"],
                              "x": None if come else side_words(e.data.get("owed") or {}),
                              "left": side_words(L.still_owed(b)) if paid and not come else None,
                              "dues": {cdue(c, d) for d in c["dues"]}, "first": cdue(c, c["first_due"]),
                              "last": cdue(c, c["dues"][-1])})
        items.sort(key=lambda it: (-it["key"], it["o"]))
        return items

    def promise_presence(self, h, present, ctx):
        """v3e: an answer prompt has "# My promises" exactly when its listener owes something (its lines are then
        read whole by `promises`)."""
        if present:
            return
        items = self.promise_items(h, ctx["idx"], ctx["tick"])
        if items:
            self.bad("promise", "section_missing", "(no # My promises)", ctx,
                     f"{len(items)} items: " + "; ".join(f"{it['kind']} to {it['to']} key {it['key']}" for it in items[:3]))
        else:
            self.cov["promise/nothing_no_section"] += 1

    def promise_parse(self, line):
        N, D = self.NM, r"by \w+ (?:today|tomorrow|on Day \d+)|when we next meet"
        for kind, rx in (("owe", rf"^I owe (?P<to>{N}) (?P<x>.+?) (?P<due>{D})\.$"),
                         ("owe", rf"^I promised to bring (?P<to>{N}) (?P<x>.+?) (?P<due>{PWS})\.$"),  # v3g
                         ("come", rf"^I promised to (?P<v>meet|come and find|come and see) (?P<to>{N}) (?P<due>{PWS})\.$"),
                         ("broke", rf"^I broke my word to (?P<to>{N}): I didn't hand them the (?P<x>.+?) I promised "
                                   rf"(?P<due>{PW}), and I haven't made good\.$"),
                         ("broke", rf"^I broke my word to (?P<to>{N}): I didn't hand them the (?P<x>.+?) I promised "
                                   rf"(?P<due>{PW}), and I still owe them (?P<left>.+?) of it\.$"),  # v4-11, Part B
                         ("broke_come", rf"^I broke my word to (?P<to>{N}): I didn't go to find them (?P<due>{PW}) "
                                        rf"as I promised, and I haven't made good\.$"),
                         ("come", rf"^I promised to come and find (?P<to>{N}) (?P<due>{D})\.$"),
                         ("broke", rf"^I broke my word to (?P<to>{N}): I didn't hand them the (?P<x>.+?) I promised "
                                   rf"(?P<due>by \w+ on Day \d+), and I haven't made good\.$"),
                         ("broke_come", rf"^I broke my word to (?P<to>{N}): I didn't go to find them (?P<due>by \w+ on "
                                        rf"Day \d+) as I promised, and I haven't made good\.$")):
            m = re.match(rx, line)
            if m:
                return {"kind": kind, "to": self.log.ids[m.group("to")], "x": m.groupdict().get("x"),
                        "due": m.group("due"), "v": m.groupdict().get("v"), "left": m.groupdict().get("left")}
        return None

    @staticmethod
    def promise_fits(it, p):
        return (it["kind"] == p["kind"] and it["to"] == p["to"] and p["due"] in it["dues"]
                and (it["x"] is None or it["x"] == p["x"]) and (p.get("v") is None or it.get("v") in (None, p["v"]))
                and it.get("left") == p.get("left"))  # v4-11, Part B: what a broken word still owes, where gives paid

    def promises(self, h, body, ctx):
        """v3e: an answer's "# My promises" section, whole: each line true of the record, in its place, none left
        out of the first three, and the "And N more." count right."""
        L, i, tick = self.log, ctx["idx"], ctx["tick"]
        raw = [x for x in body.split("\n") if x]
        for x in raw:
            if not x.startswith("- "):
                self.bad("promise", "unparsed", x, ctx)
        lines = [x[2:] for x in raw if x.startswith("- ")]
        items = self.promise_items(h, i, tick)
        total, cap = len(items), self.PROMISES_SHOWN
        more = None
        if lines and re.match(r"^And \d+ more\.$", lines[-1]):
            more = int(re.match(r"^And (\d+) more\.$", lines[-1]).group(1))
            lines = lines[:-1]
        if not total:
            self.bad("promise", "section_with_nothing", body[:120], ctx)
        for k, line in enumerate(lines):
            p = self.promise_parse(line)
            if p is None:
                self.bad("promise", "unparsed", line, ctx)
                continue
            self.cov[f"promise/{p['kind']}"] += 1
            if PLANNED.match(p["due"]):
                self.cov["promise/planned"] += 1  # v4-4: a promise with a place or a time of day
            fits = [it for it in items if self.promise_fits(it, p)]
            if not fits:
                same = [it for it in items if it["kind"] == p["kind"] and it["to"] == p["to"]]
                self.bad("promise", f"{p['kind']}_not_in_record", line, ctx,
                         f"record has {[(it['x'], sorted(it['dues'])) for it in same]}" if same else "no such item")
                continue
            if k >= len(items) or not self.promise_fits(items[k], p):
                self.bad("promise", "order", line, ctx, f"place {k}, item at {[it['key'] for it in fits]}, "
                                                       f"keys {[it['key'] for it in items[:cap]]}")
                continue
            if p["kind"].startswith("broke"):
                it = items[k]
                if p["due"] != it["first"]:
                    self.note_info("promise_broke_due_not_first", line, ctx, f"first {it['first']}")
                if p["due"] != it["last"]:
                    self.note_info("promise_broke_due_not_breach_time", line, ctx, f"at breach {it['last']}")
            self.ok("promise")
        if len(lines) < min(total, cap):
            gone = items[len(lines):min(total, cap)]
            self.bad("promise", "left_out", f"{len(gone)} of {total} not shown", ctx,
                     "; ".join(f"{it['kind']} to {it['to']} key {it['key']}" for it in gone))
        if len(lines) > cap:
            self.bad("promise", "over_cap", f"{len(lines)} lines", ctx)
        if total > cap:
            self.cov["promise/more"] += 1
            if more != total - cap:
                self.bad("promise", "more_count", f"And {more} more." if more is not None else "(no And N more.)", ctx,
                         f"{total} items")
        elif more is not None:
            self.bad("promise", "more_but_not_more", f"And {more} more.", ctx, f"{total} items")
        if not raw:
            self.bad("promise", "empty", "(empty section)", ctx)

    # ---------------------------------------------------------------- claims held
    def told_line(self, h, line, ctx):
        L, i = self.log, ctx["idx"]
        m = re.match(rf"^- Day (\d+): (?:(?:(?P<y>{self.NM}) told me|(?P<ps>People say))(?P<about> about (?P<s>{self.NM}), "
                     rf"whom I've never met)?(?P<asked>, as (?P<f>{self.NM}) asked)?: )?(?P<c>.+)$", line)
        if not m:
            return self.bad("claim", "unparsed", line, ctx)
        day = int(m.group(1))
        if m.group("ps"):  # v3, relay-4: hearsay, past the last quoted hop, names no teller
            self.cov["claim/people_say"] += 1
            if not L.hearsay:
                return self.bad("claim", "people_say_without_hearsay", line, ctx)
            if m.group("asked"):
                return self.bad("claim", "people_say_as_asked", line, ctx)
            rs = [(eid, o, hh) for (eid, o, hh, yy, rl) in L.recv.get(h, ()) if eid < i and hh >= len(L.quote)]
            if not rs:
                return self.bad("claim", "people_say_not_hearsay", line, ctx)
            why, os_ = self.find_claim(m.group("c"), h, None, before=i, every=True,
                                       cands=sorted({(o, hh) for _, o, hh in rs}))
            if why is not None:
                return self.bad("claim", why, line, ctx)
            if not any(L.ev[eid].tick // TPD + 1 == day for eid, o, hh in rs if o in os_):
                return self.bad("claim", "wrong_day", line, ctx)
            if m.group("about"):
                s_ = L.ids[m.group("s")]
                if L.met(h, s_, i):
                    return self.bad("claim", "never_met_but_met", line, ctx, self.contact_why(h, s_))
            return self.ok("claim")
        if m.group("y") is None:  # first-hand: an origin event on that day with h a party
            why, os_ = self.find_claim(m.group("c"), h, None, before=i, first=True, every=True)
            if why is not None:
                return self.bad("claim", why, line, ctx)
            if not any(L.ev[o].tick // TPD + 1 == day for o in os_):
                return self.bad("claim", "wrong_day", line, ctx, f"origins {os_[:4]} on days "
                                f"{sorted({L.ev[o].tick // TPD + 1 for o in os_})}")
            return self.ok("claim")
        y = L.ids[m.group("y")]
        days = [eid for (eid, o, hh, yy, rl) in L.recv.get(h, ()) if yy == y and eid < i
                and not (L.hearsay and hh >= len(L.quote))]  # v3, relay-4: a teller is named below the hearsay hop
        if not days:
            return self.bad("claim", "teller_never_told", line, ctx)
        why, os_ = self.find_claim(m.group("c"), h, None, teller=y, before=i, first=False, every=True)
        if why is not None:
            return self.bad("claim", why, line, ctx)
        gave = [eid for (eid, oo, hh, yy, rl) in L.recv[h] if yy == y and oo in os_ and eid < i]
        if not any(L.ev[g].tick // TPD + 1 == day for g in gave):
            return self.bad("claim", "wrong_day", line, ctx, f"given on days {sorted({L.ev[g].tick // TPD + 1 for g in gave})}")
        if m.group("asked") and not any(L.ev[g].kind == "told" and L.ev[g].data.get("for") == L.ids[m.group("f")]
                                        for g in gave):
            return self.bad("claim", "as_asked_no_told", line, ctx)
        if m.group("about"):
            s = L.ids[m.group("s")]
            if L.met(h, s, i):
                return self.bad("claim", "never_met_but_met", line, ctx, self.contact_why(h, s))
        return self.ok("claim")

    # ---------------------------------------------------------------- beliefs
    def heard_setters(self, h, x, i):
        """v4-4: the receptions (eid, origin, hops, teller, relay) before event i that may have set the heard belief
        that x broke their word which h holds at i, as Contracts._heard_word keeps it: set by a claim of a breach of
        x's that h takes up while no such belief stands, never by one of a breach whose repair h still holds. x's own
        breach to h sets it itself ("to me"), and x's own repair to h takes it away unless another of x's breaches to
        h stands unmended (Contracts._mend). A repair of x's that h takes up may lift a heard one to "paid late". What
        h still holds when a claim arrives (one it took may have been pushed out since, by the stake's keep) isn't in
        the log, so where the outcome rests on it both ways are followed: the states that may stand are carried, None
        (no belief), "own", or the reception that set it. A tell of a claim h took before may find it held as good
        already, and not be taken."""
        L = self.log
        own = [b for b in L.breach_of if b < i and L.ev[b].actor == x and L.ev[b].data["to"] == h]
        marks = [(r[0], 0, r) for r in L.recv.get(h, ()) if L.ev[r[1]].actor == x
                 and L.ev[r[1]].kind in ("breach", "mended")]
        marks += [(b, 1, b) for b in own] + [(L.mended[b], 2, b) for b in own if b in L.mended]
        states, repaired, took = {None}, set(), set()
        for at, what, r in sorted(marks, key=lambda m: m[:2]):
            if at >= i:
                break
            if what == 1:
                states = {"own"}
            elif what == 2:
                states = {"own" if any(b < at and L.mended.get(b, 10 ** 12) > at for b in own) else None}
            elif L.ev[r[1]].kind == "breach":
                maybe_not = r[1] in repaired or (r[4] and r[1] in took)
                states = {s for s in states if s is not None} | ({r} if None in states else set()) \
                    | ({None} if None in states and maybe_not else set())
                took.add(r[1])
            else:
                repaired.add(L.ev[r[1]].data.get("breach"))
                if any(s not in (None, "own") for s in states):
                    states.add(None)
        return sorted(s for s in states if s not in (None, "own"))

    def victim_others(self, h, line, i):
        """v4-4, for the self-test: the readings of whom the word was broken to, in a heard "broke" belief line, that
        a claim of its teller's behind it holds and no claim that could have set it does (v4-3 passed those)."""
        L = self.log
        m = re.match(rf"^- broke:(?P<x>\d+): .+? broke their word to (?P<v>me|someone|{self.NM}) "
                     rf"\((?:heard from (?P<y>{self.NM})|people say)\)$", line)
        if not m:
            return []
        x, ppl = int(m.group("x")), m.group("y") is None

        def victim(o, hh):
            to = L.ev[o].data["to"]
            return "me" if to == h else L.names[to] if hh <= 1 else "someone"

        def theirs(hh, yy):
            return bool(L.hearsay and hh >= len(L.quote)) == ppl and (ppl or yy == L.ids.get(m.group("y")))
        behind = {victim(o, hh) for (eid, o, hh, yy, rl) in L.recv.get(h, ()) if eid < i and theirs(hh, yy)
                  and L.ev[o].kind == "breach" and L.ev[o].actor == x}
        setters = {victim(o, hh) for (eid, o, hh, yy, rl) in self.heard_setters(h, x, i) if theirs(hh, yy)}
        return sorted(behind - setters - {m.group("v")})

    def belief(self, h, line, ctx):
        L, i = self.log, ctx["idx"]
        m = re.match(r"^- (?P<k>[\w]+(?::[\w]+)?): (?P<v>.+)$", line)
        if not m:
            return self.bad("belief", "unparsed", line, ctx)
        k, v = m.group("k"), m.group("v")
        kind, _, arg = k.partition(":")
        self.cov[f"belief/{kind}" + ("/heard" if "(heard from" in v else "")] += 1
        if kind == "supplier":
            mm = re.match(rf"^I get my (?P<w>.+) from (?P<b>{self.NM})$", v)
            if not mm or L.input_word(arg) != mm.group("w"):
                return self.bad("belief", "unparsed", line, ctx)
            last = [s for (r, s) in L.trades.get(h, []) if r < i and (
                arg in L.ev[r].data.get("goods", {}) if L.split else L.role.get(s) == arg)]  # split: keyed by the good
            if not last:
                return self.bad("belief", "no_cause", line, ctx)
            if L.names[last[-1]] != mm.group("b"):
                return self.bad("belief", "who", line, ctx, f"last supplier {L.names[last[-1]]}")
            return self.ok("belief")
        if kind == "thief":
            x = int(arg)
            mm = re.match(rf"^(?P<n>{self.NM}) is a thief(?: \(heard from (?P<y>{self.NM})\))?$", v)
            if not mm or L.ids.get(mm.group("n")) != x:
                return self.bad("belief", "who" if mm else "unparsed", line, ctx)
            own = [r for r in L.thefts.get((x, h), []) if r < i and L.ev[r].data.get("noticed")]
            if mm.group("y") is None:
                return self.ok("belief") if own else self.bad("belief", "no_cause", line, ctx)
            y = L.ids[mm.group("y")]
            heard = [tid for tid, yy in L.gossip.get((h, k), []) if tid < i and yy == y]
            if not heard:
                return self.bad("belief", "teller_never_told", line, ctx)
            if own and own[-1] > heard[0]:
                return self.bad("belief", "stale_heard", line, ctx, f"robbed in person at {own[-1]}")
            return self.ok("belief")
        if kind == "food_missing":
            if v != "someone took my food":
                return self.bad("belief", "unparsed", line, ctx)
            ok = any(r < i and L.ev[r].data.get("success") and not L.ev[r].data.get("noticed")
                     for (a, b), rs in L.thefts.items() if b == h for r in rs)
            return self.ok("belief") if ok else self.bad("belief", "no_cause", line, ctx)
        if kind in ("broke", "late"):
            x = int(arg)
            nm = re.escape(L.names[x])
            V = rf"(?P<v>me|someone|{self.NM})"  # v3f, record-lines (b): whom it was broken to
            pats = {"broke": [(rf"^{nm} broke their word to me$", "own"),
                              (rf"^{nm} broke their word to {V} \(heard from (?P<y>{self.NM})\)$", "heard"),
                              (rf"^{nm} broke their word to {V} \(people say\)$", "people"),
                              (rf"^{nm} broke their word \(heard from (?P<y>{self.NM})\)$", "heard_blank"),
                              (rf"^{nm} broke their word \(people say\)$", "people_blank")],
                    "late": [(rf"^{nm} paid me late$", "own"), (rf"^{nm} came round late$", "own_come"),
                             (rf"^{nm} broke their word to {V} and paid late \(heard from (?P<y>{self.NM})\)$", "heard"),
                             (rf"^{nm} broke their word to {V} and paid late \(people say\)$", "people"),
                             (rf"^{nm} broke their word and paid late \(heard from (?P<y>{self.NM})\)$", "heard_blank"),
                             (rf"^{nm} broke their word and paid late \(people say\)$", "people_blank")]}[kind]
            for rx, how in pats:
                mm = re.match(rx, v)
                if mm:
                    break
            else:
                return self.bad("belief", "unparsed", line, ctx)
            breaches = [b for b, (cid, cl) in L.breach_of.items() if b < i and L.ev[b].actor == x
                        and L.ev[b].data["to"] == h]
            if how.startswith("own"):
                if kind == "broke":
                    if not breaches:
                        return self.bad("belief", "no_cause", line, ctx)
                    if all(L.mended.get(b, 10 ** 12) < i for b in breaches):
                        return self.bad("belief", "state_mended", line, ctx, "every breach made good")
                    return self.ok("belief")
                mended = [L.mended[b] for b in breaches if L.mended.get(b, 10 ** 12) < i]
                if not mended:
                    return self.bad("belief", "no_cause", line, ctx)
                last = max((L.mended[b], b) for b in breaches if L.mended.get(b, 10 ** 12) < i)[1]  # v4-9: the
                come = L.contracts[L.breach_of[last][0]]["clauses"][L.breach_of[last][1]]["kind"] == "come"  # latest
                # mend words it (Contracts._mend sets "paid me late", then "came round late" where its clause is a come)
                if (how == "own_come") != come and not (how == "own" and not come):
                    return self.bad("belief", "what", line, ctx)
                return self.ok("belief")
            want = "breach" if kind == "broke" else "mended"
            if how.endswith("_blank"):  # v3f: a heard broken word that names no one it was broken to
                return self.bad("belief", "victim_blank", line, ctx)

            def victim(o, hh):  # v3f, record-lines (b): as the claim behind the belief has it at its hop
                to = L.ev[o].data["to"]
                return "me" if to == h else L.names[to] if hh <= 1 else "someone"
            if how == "people":  # v3, relay-4: heard as hearsay, from no one named
                self.cov[f"belief/{kind}/people_say"] += 1
                got = [(o, hh) for (eid, o, hh, yy, rl) in L.recv.get(h, ()) if eid < i and L.hearsay
                       and hh >= len(L.quote) and L.ev[o].kind == want and L.ev[o].actor == x]
                if not got:
                    return self.bad("belief", "people_say_not_heard", line, ctx)
            else:
                y = L.ids[mm.group("y")]
                got = [(o, hh) for (eid, o, hh, yy, rl) in L.recv.get(h, ()) if eid < i and yy == y
                       and not (L.hearsay and hh >= len(L.quote)) and L.ev[o].kind == want and L.ev[o].actor == x]
                if not got:
                    return self.bad("belief", "teller_never_told", line, ctx)
            self.cov[f"belief/{kind}/victim_" + ("me" if mm.group("v") == "me" else "someone" if mm.group("v") == "someone"
                                                 else "name")] += 1
            if kind == "broke":  # v4-4: the claim that set the belief (heard_setters), not any claim behind it
                got = [(o, hh) for (eid, o, hh, yy, rl) in self.heard_setters(h, x, i)
                       if bool(L.hearsay and hh >= len(L.quote)) == (how == "people") and (how == "people" or yy == y)]
                if not got:
                    return self.bad("belief", "setter", line, ctx, "no claim that could have set it came from its teller")
            if not any(victim(o, hh) == mm.group("v") for o, hh in got):
                return self.bad("belief", "victim", line, ctx, f"claims behind it: {[(o, hh, victim(o, hh)) for o, hh in got]}")
            return self.ok("belief")
        return self.bad("belief", "unparsed", line, ctx)

    # ---------------------------------------------------------------- relationship notes
    def relnote(self, h, line, ctx):
        L, i = self.log, ctx["idx"]
        m = re.match(rf"^- (?P<n>{self.NM})(?: \(#(?P<id>\d+)\))?: affinity (?P<a>-?\d+)(?P<nm>, never met)?(?:, (?P<note>.+))?$",
                     line)
        if not m:
            return self.bad("relnote", "unparsed", line, ctx)
        if m.group("id") is not None and L.names.get(int(m.group("id"))) != m.group("n"):
            return self.bad("relnote", "who", line, ctx)
        x = L.ids[m.group("n")]
        if ctx["kind"] != "decide":  # v3, met-truth's tag; a decision's one line is of the one asking, face to face
            met = L.met(h, x, i)
            if m.group("nm") and met:
                self.bad("know", "people_never_met_but_met", line, ctx, self.contact_why(h, x))
            elif not m.group("nm") and not met:
                self.bad("know", "people_untagged_never_met", line, ctx)
            else:
                self.ok("know")
        note = m.group("note")
        if note is None:
            return
        self.cov[f"relnote/{note}"] += 1
        if note in ("stole from me", "tried to rob me"):
            rs = [r for r in L.thefts.get((x, h), []) if r < i and L.ev[r].data.get("noticed")]
            if not rs:
                return self.bad("relnote", "no_cause", line, ctx)
            last = self._last_relnote(h, x, i)
            if last is not None and last[1] != note:
                return self.bad("relnote", "stale", line, ctx, f"latest cause says {last[1]!r} ({last[0]})")
            return self.ok("relnote")
        if note in ("broke their word to me", "paid me late"):
            last = self._last_relnote(h, x, i)
            if last is None:
                return self.bad("relnote", "no_cause", line, ctx)
            if last[1] != note:
                return self.bad("relnote", "stale", line, ctx, f"latest cause says {last[1]!r} ({last[0]})")
            return self.ok("relnote")
        return self.bad("relnote", "unparsed", line, ctx)

    def _last_relnote(self, h, x, i):
        """The note h's relationship with x should carry by the log: the latest of a noticed theft or attempt by x
        on h, a breach by x to h, its mend."""
        L, best = self.log, None
        for r in L.thefts.get((x, h), []):
            if r < i and L.ev[r].data.get("noticed"):
                best = max(best or (-1, ""), (r, "stole from me" if L.ev[r].data.get("success") else "tried to rob me"))
        for b in L.breach_of:
            if b < i and L.ev[b].actor == x and L.ev[b].data["to"] == h:
                best = max(best or (-1, ""), (b, "broke their word to me"))
                mid = L.mended.get(b)
                if mid is not None and mid < i:
                    best = max(best, (mid, "paid me late"))
        return best

    # ---------------------------------------------------------------- tails: debts, tells, comes, claims said aloud
    def open_hand(self, by, to, i):
        """Open hand clauses by `by` to `to` as the log has them before event i."""
        L, out = self.log, []
        for cid, rec in L.contracts.items():
            if cid >= i:
                continue
            for c in rec["clauses"]:
                if c["by"] == by and c["to"] == to and c["state"] == "open" and c["kind"] != "come":
                    out.append(c)
        return out

    def open_come(self, by, to, i):
        """aim_comes: open clauses to come by `by` to `to` as the log has them before event i (a meeting's other half
        falls away with the first's breach: Log's v4-9 void)."""
        return [c for cid, rec in self.log.contracts.items() if cid < i for c in rec["clauses"]
                if c["by"] == by and c["to"] == to and c["state"] == "open" and c["kind"] == "come"]

    def holds_nothing(self, a, b, i):
        """aim_comes' build: the log holds nothing between a and b before event i, either way (no open clause of
        goods, no word of goods broken and not made good, no open promise to come): whom a who plant names."""
        L = self.log
        return not any(self.open_hand(x, y, i) or self.open_come(x, y, i)
                       or any(L.ev[k].data.get("owed") for k in self.unmended(x, y, i)) for x, y in ((a, b), (b, a)))

    def unmended(self, by, to, i):
        L = self.log
        return [b for b in L.breach_of if b < i and L.ev[b].actor == by and L.ev[b].data["to"] == to
                and L.mended.get(b, 10 ** 12) >= i]

    def plea_tail(self, h, kind, body, ctx):
        """v3, contract-3: the asker's turn states its ask as the `plea` event holds it; the asked one's turn quotes
        the line the asker said and states the answer the engine drew, in the tail and in the SCHEMA's field."""
        L, i, N = self.log, ctx["idx"], self.NM
        if kind == "plea":
            m = re.search(rf"(?:^| )You are talking with (?P<w>{N})\. Your ask: you are short of food today, so you ask "
                          rf"(?P<w2>{N}) (?:to lend you 1 food now, and you offer to pay them (?P<n>\d+) coin "
                          rf"(?P<due>by \w+ on Day \d+)|for 1 food)\. says is what you say to (?P<w3>{N}) now, aloud", body)
            if not m:
                return self.bad("plea", "unparsed", body[-300:], ctx)
            self.cov["plea/ask"] += 1
            if not m.group("w") == m.group("w2") == m.group("w3"):
                return self.bad("plea", "who", m.group(0), ctx)
            ps = [p for p in L.pleas.get((h, L.ids[m.group("w")]), []) if p < i]
            if not ps:
                return self.bad("plea", "no_plea", m.group(0), ctx)
            d = L.ev[ps[-1]].data
            lend = m.group("n") is not None
            if lend != (d["rule"] == "lend"):
                return self.bad("plea", "rule", m.group(0), ctx, f"log: {d['rule']}")
            if lend and (int(m.group("n")) != d["price"] or m.group("due") != due_words(d["due"])):
                return self.bad("plea", "terms", m.group(0), ctx, f"log: {d['price']} coin {due_words(d['due'])}")
            return self.ok("plea")
        m = re.search(rf'(?:^| )(?P<w>{N}) just said to you: "(?P<q>[^"]*)" They ask you for food\. Your answer, as it '
                      rf'stands: (?P<a>.+?)\. You answer them now\.', body)
        if not m:
            return self.bad("plea", "unparsed", body[-300:], ctx)
        self.cov["plea/answer"] += 1
        w = L.ids[m.group("w")]
        ps = [p for p in L.pleas.get((w, h), []) if p < i]
        if not ps:
            return self.bad("plea", "no_plea", m.group(0), ctx)
        p = ps[-1]
        d = L.ev[p].data
        said = [v for v in L.plea_voiced.get(p, []) if v < i and L.ev[v].actor == w and L.ev[v].data["to"] == h]
        if not said:
            return self.bad("plea", "never_said", m.group(0), ctx)
        if not self._quoted(m.group("q"), L.ev[said[-1]].data["says"], 140):
            return self.bad("plea", "quote", m.group(0), ctx)
        want = ("no: you give them nothing" if not d["yes"] else
                f"yes: you hand {m.group('w')} 1 food now, and they owe you {d['price']} coin {due_words(d['due'])}"
                if d["rule"] == "lend" else
                f"yes: you have no food to spare now, but you will bring {m.group('w')} 1 food {due_words(d['due'])}")
        if m.group("a") != want:
            return self.bad("plea", "answer", m.group(0), ctx, f"log: {want}")
        field = re.search(r'"you answer":"(?P<a>[^"]*)"', ctx.get("prompt", ""))
        if field is None or field.group("a") != want:
            return self.bad("plea", "answer_field", field.group(0) if field else "(no field)", ctx, f"log: {want}")
        return self.ok("plea")

    def tail(self, h, kind, body, ctx):
        L, i, t = self.log, ctx["idx"], ctx["tick"]
        if kind == "answer":
            self.feel_gate(h, body, ctx)  # living-3
        N = self.NM
        if kind in ("plea", "plea_back"):
            self.plea_tail(h, kind, body, ctx)
        if kind in ("answer", "decide"):
            sp = None
            m = re.search(rf"(?:^| )(?P<s>{N}) said to you: \"", body) if kind == "answer" else \
                re.search(rf" (?P<s>{N}) (?:asks you for|offers) ", body)
            if m:
                sp = L.ids[m.group("s")]
            rec = re.search(rf" Today you have given (?P<s>{N}) (?P<g>\d+) food and refused them (?P<r>\d+) times\.", body)
            if rec:
                self.cov["debt/given_today"] += 1
                s = L.ids[rec.group("s")]
                given = len([d for d in L.talk_deals.get((h, s, t // TPD), []) if d < i])
                refused = self.refusals(h, s, t, i)
                if int(rec.group("g")) != given:
                    self.bad("debt", "given_count", rec.group(0).strip(), ctx, f"log: {given} given today")
                elif refused is not None and int(rec.group("r")) != refused:
                    self.bad("debt", "refused_count", rec.group(0).strip(), ctx, f"log: {refused} refused today")
                else:
                    self.ok("debt")
                sp = s if sp is None else sp
            if sp is not None and "You can't give food now, as you already said yes to them today." in body:
                self.cov["debt/said_yes_today"] += 1  # v3: talk-1's reason (TALK_WHY["said_yes"]), first reached by meet-1's worlds
                if any(d < i for d in L.talk_deals.get((h, sp, t // TPD), [])):
                    self.ok("debt")
                else:
                    self.bad("debt", "said_yes_but_none", "you already said yes to them today", ctx, "no yes moved today")
            if sp is not None:
                spn = L.names[sp]
                if "Every yes of yours was handed over at once, so you owe them nothing." in body:
                    self.cov["debt/owe_nothing"] += 1
                    own = self.open_hand(h, sp, i)
                    br = self.unmended(h, sp, i)
                    if own:
                        self.bad("debt", "owe_nothing_but_open", "you owe them nothing", ctx,
                                 f"open: {[side_words(c['what']) + ' ' + due_words(c['due']) for c in own]}")
                    elif br:
                        self.bad("debt", "owe_nothing_but_broken", "you owe them nothing", ctx,
                                 f"unmended breach {br}")
                    else:
                        self.ok("debt")
                if "No promise stands between you and them, so you owe them nothing" in body:
                    self.cov["debt/no_promise"] += 1
                    if self.open_hand(h, sp, i) or self.open_hand(sp, h, i) or self.unmended(h, sp, i) \
                            or self.unmended(sp, h, i):  # v3f, record-lines (c): the speaker's broken word too
                        self.bad("debt", "no_promise_but_one", "No promise stands between you and them", ctx)
                    else:
                        self.ok("debt")
                for mm in re.finditer(rf" You owe (?P<s>{N}) (?P<x>.+?)\.(?= |$)", body):
                    self.cov["debt/you_owe" + ("_nothing" if mm.group("x") == "nothing" else "")] += 1
                    s = L.ids[mm.group("s")]
                    if mm.group("x") == "nothing":
                        br = self.unmended(h, s, i)
                        if self.open_hand(h, s, i):
                            self.bad("debt", "owe_nothing_but_open", mm.group(0).strip(), ctx)
                        elif br:
                            self.bad("debt", "owe_nothing_but_broken", mm.group(0).strip(), ctx, f"unmended breach {br}")
                        else:
                            self.ok("debt")
                        continue
                    self.owed_fact(h, s, mm.group("x"), mm.group(0).strip(), ctx)
                for mm in re.finditer(rf" (?P<s>{N}) owes you (?P<x>.+?)\.(?= |$)", body):
                    self.cov["debt/owes_you" + ("_nothing" if mm.group("x") == "nothing" else "")] += 1
                    s = L.ids[mm.group("s")]
                    if mm.group("x") == "nothing":
                        br = self.unmended(s, h, i)
                        if self.open_hand(s, h, i):
                            self.bad("debt", "owes_nothing_but_open", mm.group(0).strip(), ctx)
                        elif br:
                            self.bad("debt", "owes_nothing_but_broken", mm.group(0).strip(), ctx, f"unmended breach {br}")
                        else:
                            self.ok("debt")
                        continue
                    self.owed_fact(s, h, mm.group("x"), mm.group(0).strip(), ctx)
                if " That promise stands." in body:
                    self.cov["debt/stands"] += 1
                    self.ok("debt") if self.open_hand(h, sp, i) else \
                        self.bad("debt", "stands_but_none", "That promise stands.", ctx)
                if kind == "answer":
                    self.tw_tail(h, sp, body, ctx)  # v4-7, two-way (#244)
                # tells and comes (relay-1 R11, R12; relay-3b)
                for mm in re.finditer(rf" You have not yet told (?P<w>.+?) what (?P<s>{N}) asked you to pass on\.", body):
                    s = L.ids[mm.group("s")]
                    for who in self.names_listed(mm.group("w")):
                        self.tell_state(h, who, s, "open", mm.group(0).strip(), ctx)
                for mm in re.finditer(rf" You (?P<e>told|never got to tell) (?P<w>.+?) what (?P<s>{N}) asked you to pass on\.", body):
                    s = L.ids[mm.group("s")]
                    for who in self.names_listed(mm.group("w")):
                        self.tell_state(h, who, s, "told" if mm.group("e") == "told" else "lapsed", mm.group(0).strip(), ctx)
                for mm in re.finditer(rf" (?P<s>{N}) asks you to come to them\. You will(?P<y>: you go and find| not go)", body):
                    s = L.ids[mm.group("s")]
                    self.come_fact(h, s, "yes" if mm.group("y").startswith(":") else "no", mm.group(0).strip(), ctx)
                for mm in re.finditer(rf" (?P<s>{N}) is here\.", body):  # met-truth: one here it never met
                    s = L.ids[mm.group("s")]
                    self.cov["know/here"] += 1
                    here = re.search(r" Here: (.*?)\.(?= [A-Z])", body)
                    listed = here.group(1) if here else ""
                    if re.search(r"\d+ (?:others|people)$", listed):
                        self.cov["know/here_crowd_cut"] += 1  # a cut list can't show it: unread, not failed
                    elif not re.search(rf"(?:^|, | and ){re.escape(L.names[s])} \(", listed):
                        self.bad("know", "here_not_here", mm.group(0).strip(), ctx, f"Here: {listed[:120]}")
                    else:
                        self.ok("know")
                for mm in re.finditer(rf" You know (?P<s>{N})\.", body):
                    s = L.ids[mm.group("s")]
                    self.cov["know/answer"] += 1
                    if not L.met(h, s, i):
                        here = re.search(r" Here: (.*?)\.(?= [A-Z])", body)
                        self.bad("know", "know_but_never_met", mm.group(0).strip(), ctx, self.hearsay_why(h, s, i)
                                 + ("; s is here" if here and L.names[s] in here.group(1) else ""))
                    else:
                        self.ok("know")
        if kind == "deliberate":
            self.occasion(h, body, ctx)
        if kind == "pass":
            m = re.search(rf" You are talking with (?P<x>{N})\. You tell them this, which (?:(?P<src>{N}) told you|you know first-hand): (?P<c>.+?)\.(?: (?P<a>{N}) asked you to pass it on to (?P=x)\.)? says is ", body)
            if not m:
                return self.bad("claim", "pass_unparsed", body[:160], ctx)
            src = L.ids.get(m.group("src")) if m.group("src") else None
            self.cov["claim_in/pass"] += 1
            why, o = self.find_claim(m.group("c"), h, h, teller=src, before=i, first=src is None)
            if why is not None:
                return self.bad("claim", "pass_" + why, m.group(0).strip()[:240], ctx)
            self.ok("claim")
        if kind == "heard":
            m = re.search(rf" (?P<y>{N}) just said to you: \"(?P<line>.*)\" What you now know of it: (?P<c>.+?)\. You (?:know|have never met) (?P<s>{N})\.", body, re.S)
            if not m:
                return self.bad("claim", "heard_unparsed", body[:160], ctx)
            y = L.ids[m.group("y")]
            self.cov["claim_in/heard"] += 1
            vs = [(v, o) for v, o in L.voiced.get((y, h), []) if v < i]
            if not vs:
                return self.bad("claim", "heard_no_pass", m.group(0)[:200], ctx)
            o = vs[-1][1]
            hops = sorted({hh for (eid, oo, hh, yy, rl) in L.recv.get(h, ()) if oo == o and eid < i}
                          | ({0} if o in L.party.get(h, ()) else set()))
            why, _ = self.find_claim(m.group("c"), h, h, before=i, cands=[(o, x) for x in hops])
            if why is not None:
                return self.bad("claim", "heard_" + why, ("What you now know of it: " + m.group("c"))[:240], ctx,
                                f"origin {o} hops {hops}")
            self.ok("claim")
            s = L.ids[m.group("s")]
            if " You have never met " in m.group(0) and L.met(h, s, i):
                self.bad("claim", "never_met_but_met", f"You have never met {m.group('s')}.", ctx,
                         self.contact_why(h, s))
            elif " You know " in m.group(0):
                self.cov["know/heard"] += 1
                if not L.met(h, s, i):
                    self.bad("know", "know_but_never_met", f"You know {m.group('s')}.", ctx, self.hearsay_why(h, s, i))
                else:
                    self.ok("know")
            mc = re.search(rf" (?P<s>{N}) asks you to come to them\. You will(?P<y>: you go and find| not go)", body)
            if mc:
                self.come_fact(h, L.ids[mc.group("s")], "yes" if mc.group("y").startswith(":") else "no",
                               mc.group(0).strip(), ctx, heard=True)

    # ---------------------------------------------------------------- v4-7: two-way (#244) and interpret (#242)
    def tw_tail(self, h, sp, body, ctx):
        """v4-7: an answer tail's comes the speaker owes the listener on its own word ("X promised to meet you at the
        market at 15:00 tomorrow.", TwoWay._tw_comes) and why its promises held nothing within the hour ("What X
        just promised you holds nothing: ...", _tw_unheld_said): each one said is in the log, and none is left out
        where the tail states what the two owe each other (the record line's "you owe them nothing" was there:
        Contracts._tail_owed)."""
        L, i, t = self.log, ctx["idx"], ctx["tick"]
        n = L.names[sp]
        comes = [f"{n} promised to {plan_verb(c, 'you')} {cdue(c, c['due'], t)}."
                 for cid, rec in sorted(L.contracts.items()) if cid < i for c in rec["clauses"]
                 if c.get("tw") is not None and c["kind"] == "come" and c["by"] == sp and c["to"] == h
                 and c["state"] == "open"]
        held = [f"What {n} just promised you holds nothing: {TW_WHY[L.ev[u].data['why']]}."
                for u in L.unheld.get((sp, h), []) if u < i and t - L.ev[u].tick <= PLAN_WAIT
                and TW_WHY.get(L.ev[u].data["why"])]
        for m in re.finditer(rf"(?:^| )(?P<s>{self.NM}) promised to (?:meet|come and see) you [^.]+?\.(?= |$)", body):
            line = m.group(0).strip()
            self.cov["tw/come"] += 1
            if re.search(r"at \d\d:00 ", line):
                self.cov["tw/come_hour"] += 1
            if "'s home" in line:
                self.cov["tw/come_home"] += 1
            self.ok("tw") if line in comes else self.bad("tw", "come_not_in_log", line, ctx, f"log: {comes}")
        for m in re.finditer(rf"(?:^| )What (?P<s>{self.NM}) just promised you holds nothing: [^.]+\.(?= |$)", body):
            line = m.group(0).strip()
            self.cov["tw/unheld"] += 1
            self.ok("tw") if line in held else self.bad("tw", "unheld_not_in_log", line, ctx, f"log: {held}")
        rec = re.search(rf" Today you have given {re.escape(n)} \d+ food and refused them \d+ times\.", body)
        if rec is None or body[rec.end():].startswith(" Nothing else changes hands in this talk."):
            return  # no record of what the two owe each other in this tail (an offer's or a promise's answer)
        for x in comes + held:
            if f" {x}" not in body:
                self.bad("tw", "come_missing" if x in comes else "unheld_missing", x, ctx)
            else:
                self.cov["tw/present"] += 1

    def interp_standing(self, sp, li, i, tick):
        """v4-7: what stands between the two as interpret's prompt says it (Interpret._interp_standing), from the
        log before event i: the villager's ask or quote standing with the player's body, then each open clause
        between them in the record's order, its place and time as interpret's slots hold them."""
        L, items = self.log, []
        nm = {sp: L.names[sp], li: L.names[li]}
        body, vil = (sp, li) if sp in L.held else (li, sp)
        for q, e in sorted(L.asks_open.items()):
            if q >= i or e.actor != vil or e.data.get("to") != body:
                continue
            by, other, act = nm[vil], nm[body], e.data.get("action")
            if act == "sell_to":
                items.append(f"{by} offered to sell {other} 1 food for {e.data['price'] - e.data.get('paid', 0)} coin, "
                             f"and {other} hasn't answered.")
            elif act in ("ask_food", "ask_kin"):
                items.append(f"{by} asked {other} for 1 food now, and {other} hasn't answered.")
            elif act in YESNO_WORDS:
                items.append(f"{by} asked {other} {YESNO_WORDS[act].format(who=other, price=L.price)}, and {other} "
                             "hasn't answered.")
        for cid in sorted(L.contracts):
            rec = L.contracts[cid]
            if cid >= i or set(rec["parties"]) != {sp, li}:
                continue
            for k, c in enumerate(rec["clauses"]):
                if c["state"] != "open" or (c.get("mine") and any(x["state"] == "broken" for x in rec["clauses"])):
                    continue  # (the player's half falls away when the villager's clause broke: Contracts._mine_after)
                at = c.get("at") if c.get("tw") != "soon" else None
                if at is not None:  # a miss moves a clause's hour a day on with its due (Contracts: plans-1, "the
                    src = rec["clauses"][0] if c.get("mine") else c  # same hour, a day on"); the player's half of a
                    at += src["due"] - src["first_due"]  # meeting holds the villager's (plans-2a)
                when = at if at is not None else c["due"] if c["due"] is not None else tick
                place = c.get("place")
                where = f"in {INTERP_PLACES[place]}" if place == "woods" else f"at {INTERP_PLACES[place]}" \
                    if place in INTERP_PLACES else f"at {nm[sp]}'s home" if place is not None and place == TW["home"].get(sp) \
                    else f"at {nm[li]}'s home" if place is not None and place == TW["home"].get(li) \
                    else "somewhere not on the list" if place else ""
                day = {0: "today", 1: "tomorrow", 2: "the day after tomorrow"}.get(when // TPD - tick // TPD,
                                                                                    "on another day")
                hour = f" at {(when % TPD) // 6:02d}:00" if at is not None and c.get("tw") not in ("day", "soon") else ""
                said = " ".join(x for x in (where, hour.strip() if c.get("tw") == "soon" else day + hour) if x)
                slots = f" {said}" if said else ""
                by, other = nm[c["by"]], nm[li if c["by"] == sp else sp]
                if c["kind"] == "come":
                    items.append(f"{by} promised to come and see {other}{slots}. It still stands.")
                    continue
                for g in ("food", "coin", "wood", "tools", "hoe", "axe", "remedy"):
                    if c["what"].get(g):
                        items.append(f"{by} promised to bring {other} {c['what'][g]} {g}{slots}. It still stands.")
        return items

    def interp_check(self, prompt, sp, li, eid, tick, idx):
        """v4-7: interpret's prompt as it is filed (Interpret._interp_file, #242): its clock and "now", who is
        talking, the line it reads (the log's words), the places it may name (the two homes), the earlier lines
        between the two and "What stands between them now:", each against the log."""
        L = self.log
        L.sync(idx)
        ctx = {"agent": li, "kind": "interpret", "tick": tick, "idx": idx, "prompt": prompt}
        self.cov["interp/prompts"] += 1
        sn, ln = L.names[sp], L.names[li]
        m = re.search(r"\n\nIt is (?P<now>Day \d+, \d\d:\d\d), in a small farming village\. (?P<s>.+?) and (?P<l>.+?) "
                      r"are talking face to face\.\nEarlier between them:\n(?P<earlier>.*?)\nWhat stands between them "
                      r"now:\n(?P<stands>.*?)\n\n(?P<s2>.+?) says to (?P<l2>.+?): \"(?P<line>.*)\"\n\nWhat does "
                      r"(?P<s3>.+?)'s line do\?\n", prompt, re.S)
        hn = re.search(r"now, right away or at once is (\d+)\. not said where no time is named", prompt)
        wh = re.search(r'"where":"([^"]*)"', prompt)
        if m is None or hn is None or wh is None:
            return self.bad("interp", "unparsed", prompt[:200], ctx)
        if m.group("now") != f"Day {tick // TPD + 1}, {hm(tick)}" or int(hn.group(1)) != (tick % TPD) * 10 // 60:
            self.bad("interp", "clock", m.group("now") + f"; now is {hn.group(1)}", ctx,
                     f"filed at tick {tick} (Day {tick // TPD + 1}, {hm(tick)})")
        else:
            self.ok("interp")
        if (m.group("s"), m.group("l"), m.group("s2"), m.group("l2"), m.group("s3")) != (sn, ln, sn, ln, sn):
            self.bad("interp", "who", f"{m.group('s')} and {m.group('l')}; {m.group('s2')} says to {m.group('l2')}",
                     ctx, f"log: {sn} to {ln}")
        else:
            self.ok("interp")
        e = L.ev[eid]
        words = e.data.get("text", "") if e.kind == "said" else e.data.get("says", "") if e.kind == "reply" else None
        if words is None or e.actor != sp or e.data.get("with") != li or m.group("line") != words:
            self.bad("interp", "line", m.group("line")[:200], ctx, f"log: {e.kind} {words!r:.200}")
        else:
            self.ok("interp")
        where = wh.group(1).split("|")
        places = [w for w in INTERP_PLACES.values() if w in where[:-4]]
        if where[-4:] != [f"{sn}'s home", f"{ln}'s home", "not said", "not on the list"] or where[:-4] != places:
            self.bad("interp", "where", wh.group(1)[:200], ctx, f"log: {sn} to {ln}")
        else:
            self.ok("interp")
        before = L.interp.get(tuple(sorted((sp, li))), [])[-4:]
        want = "\n".join(f'{L.names[w]}: "{L.ev[x].data.get("text", "") if L.ev[x].kind == "said" else L.ev[x].data.get("says", "")}"'
                         for w, x in before) or "(nothing yet)"
        self.cov["interp/earlier_lines"] += len(before)
        if m.group("earlier") != want:
            self.bad("interp", "earlier", m.group("earlier")[:300], ctx, f"log: {want[:300]}")
        else:
            self.ok("interp")
        got = [] if m.group("stands") == "- Nothing." else [x[2:] if x.startswith("- ") else "?" + x
                                                            for x in m.group("stands").split("\n")]
        want = self.interp_standing(sp, li, idx, tick)
        self.cov["interp/stands"] += len(got)
        self.cov["interp/stands_promise"] += sum(" promised to " in x for x in got)
        self.cov["interp/stands_hour"] += sum(bool(re.search(r" at \d\d:00\. It still stands\.$", x)) for x in got)
        for x in got:
            if x not in want:
                self.bad("interp", "stands_not_in_log", x, ctx, f"log: {want}")
        for x in want:
            if x not in got:
                self.bad("interp", "stands_missing", x, ctx, f"said: {got}")
        if sorted(got) == sorted(want):
            self.ok("interp") if got == want else self.bad("interp", "stands_order", str(got)[:300], ctx, f"log: {want}")

    def contact_why(self, h, s):
        """The first face-to-face contact the log has between h and s, said as its event."""
        L = self.log
        if s in L.fam.get(h, ()):
            return "family"
        c = L.contact.get((h, s))
        if c is None:
            return "no contact"
        e = L.ev[c]
        what = e.data.get("action") or e.data.get("move") or ""
        return f"contact {c}: {e.kind} {what} {e.data.get('why', '')} by {L.names.get(e.actor)}".rstrip()

    def occasion(self, h, body, ctx):
        """A deliberation's "Why you stop to think": the event it names, by whom to h, before the prompt (an
        occasion fades in hours; two days back is allowed). v4-5: an intent's end is read against the log's intent
        ends; hunger against the section's own numbers and the engine's state at the prompt's tick; a person here
        against the section's "Here:" list and the holder's affinity at the prompt's tick."""
        L, i, t = self.log, ctx["idx"], ctx["tick"]
        m = re.search(r" Why you stop to think: (?P<o>.+?)\.(?= [A-Z]|$)", body, re.S)
        if not m:
            return
        o = m.group("o")
        N = self.NM
        W = rf"(?P<w>{N}) \(#(?P<id>\d+)\)"
        since = t - 2 * TPD

        def evs(kinds, pred):
            return any(L.ev[j].tick >= since and pred(L.ev[j]) for j in L.party.get(h, ()) if j < i
                       and L.ev[j].kind in kinds)

        def done(sub, ok, why=""):
            self.cov["occasion/" + sub] += 1
            return self.ok("occasion") if ok else self.bad("occasion", "no_cause", m.group(0).strip(), ctx, why or sub)
        mm = re.match(rf"^{W}(?P<rest>.*)$", o)
        if mm:
            w, rest = L.ids.get(mm.group("w")), mm.group("rest")
            if w is None or str(w) != mm.group("id"):
                return self.bad("occasion", "who", m.group(0).strip(), ctx)
            g = re.match(r"^ gave you (?P<x>.+)$", rest)
            if g:
                x = g.group("x")
                return done("gift", evs(("receipt",), lambda e: e.actor == w and e.data.get("to") == h and e.data.get("ok")
                                        and (e.data.get("action") == "hand" or (
                                            e.data.get("action") in ("give_food", "give_coin") and x == "{} {}".format(
                                                gift_count(e.data, "food" if e.data["action"] == "give_food" else "coin"),
                                                "food" if e.data["action"] == "give_food" else "coin")) or (
                                            e.data.get("action") == "offer" and e.data.get("why") == "gave"))))
            if rest == " refused to share food with you":
                return done("refused", evs(("receipt", "mind_answer"), lambda e: (
                    e.kind == "receipt" and e.actor == h and e.data.get("to") == w and e.data.get("why") in
                    ("refused", "kin refused")) or (e.kind == "mind_answer" and e.actor == w)) or any(
                    L.ev[j].tick >= since and L.ev[j].kind == "reply" and L.ev[j].actor == w and
                    L.ev[j].data.get("with") == h and L.ev[j].data.get("answer") == "no" for j in range(max(0, i - 4000), i)))
            if rest in (" robbed you", " tried to rob you"):
                ok = any(L.ev[r].tick >= since and bool(L.ev[r].data.get("success")) == (rest == " robbed you")
                         and L.ev[r].data.get("noticed") for r in L.thefts.get((w, h), []) if r < i)
                return done("robbed" if rest == " robbed you" else "rob_tried", ok)
            k = re.match(r"^ handed you the (?P<x>.+) they owed you$", rest)
            if k:
                ok = any(e.tick >= since and e.actor == w and e.data["to"] == h and side_words(e.data.get("gives") or {}) == k.group("x")
                         for e in (L.ev[j] for j in L.party.get(h, ()) if j < i) if e.kind in ("kept", "mended"))
                return done("repaid", ok)
            k = re.match(r"^ did not hand you the (?P<x>.+) they promised you$", rest)
            if k:
                ok = any(e.tick >= since and e.actor == w and e.data["to"] == h and side_words(e.data.get("owed") or {}) == k.group("x")
                         for e in (L.ev[j] for j in L.party.get(h, ()) if j < i) if e.kind == "breach")
                return done("let_down", ok)
            for txt, kind_, sub in ((" came to find you, as they promised", "kept", "came"),
                                    (" came to find you late, making good their word", "mended", "came_late"),
                                    (" never came, though they promised you", "breach", "no_show")):
                if rest == txt:
                    return done(sub, evs((kind_,), lambda e: e.actor == w and e.data["to"] == h))
            q = re.match(r'^ said to you: "(?P<q>.*)"$', rest, re.S)
            if q:
                return done("spoken", evs(("said",), lambda e: e.actor == w and e.data.get("with") == h
                                          and self._quoted(q.group("q"), e.data.get("text", ""), 200)))
            ph = re.match(r"^, whom you (?P<rel>.+), is here$", rest)
            if ph:  # v4-5
                self.cov["occasion/person_here"] += 1
                here = re.search(r" Here: (.*?)\.(?= [A-Z]|$)", body)
                listed = here.group(1) if here else ""
                if not re.search(r"\d+ (?:others|people)$", listed) and not re.search(
                        rf"(?:^|, | and )(?:{re.escape(L.names[w])} \(|#{w} \()", listed):  # a deliberation lists ids
                    return self.bad("occasion", "person_not_here", m.group(0).strip(), ctx, f"Here: {listed[:120]}")
                if self.live is None:
                    return self.cov.update(["occasion/person_rel_unread"])
                aff = self.live.state["agents"][h]["relationships"].get(str(w), {}).get("affinity", 0)
                if ph.group("rel") != notice_words(aff):
                    return self.bad("occasion", "person_rel", m.group(0).strip(), ctx, f"affinity {aff}")
                return self.ok("occasion")
            return self.note_info("occasion_unread", o[:160], ctx)
        if o == "some of your food went missing":
            ok = any(L.ev[r].tick >= since and L.ev[r].data.get("success") and not L.ev[r].data.get("noticed")
                     for (a, b), rs in L.thefts.items() if b == h for r in rs if r < i)
            return done("food_missing", ok)
        if o == "a fire burned your family's food":
            fam = L.family_of.get(h)
            return done("fire", any(L.ev[j].data.get("family") == fam and L.ev[j].tick >= since
                                    for j in L.fires if j < i))
        f = re.match(r"^you could not (?P<a>.+?) \((?P<w>.+)\)$", o)
        if f:
            act, why = f.group("a").replace(" ", "_"), f.group("w")
            fail = {"no food for sale": "no stock", "not enough coin": "no coin"}.get(why, why)
            return done("failed", any(L.ev[j].data.get("action") == act and L.ev[j].data.get("why") == fail
                                      and L.ev[j].tick >= since for j in L.fails.get(h, ()) if j < i))
        sk = re.match(r"^you are sick; it passes in about (?P<n>\d+) days?", o)
        if sk:
            sick = [k for j, k in L.sick.get(h, ()) if j < i]
            return done("sick", bool(sick) and sick[-1] == "sick")
        ie = re.match(r"^you (?P<k>did|had to give up on) what you set out to do: ", o)
        if ie:  # v4-5: the goal is the mind's own words, so it is read whole from the section, not from `o`
            from asiimov.sim import BUY_FAIL_TEXT, OCCASION_TICKS
            want = "intent_done" if ie.group("k") == "did" else "intent_failed"
            sub_ = "intent_done" if want == "intent_done" else "blocked"
            said = body[m.start("o") + ie.end():]
            self.cov["occasion/" + sub_] += 1
            for j, k2, goal, why in L.intent_ends.get(h, ()):
                if j < i and k2 == want and goal is not None and L.ev[j].tick > t - OCCASION_TICKS:
                    reason = f" ({BUY_FAIL_TEXT[why]})" if want == "intent_failed" and why in BUY_FAIL_TEXT else ""
                    if said.startswith(goal + reason + "."):
                        return self.ok("occasion")
            ends = [(k2, goal, why) for j, k2, goal, why in L.intent_ends.get(h, ()) if j < i][-2:]
            return self.bad("occasion", "intent_end", m.group(0).strip()[:200], ctx, f"its last ends: {ends}")
        if o in HUNGER_OCC:  # v4-5
            coin_ok = HUNGER_OCC[o]
            self.cov["occasion/hunger"] += 1
            nb = re.search(r"(?:^| )Hunger (?P<hu>\d+)/1000\. You carry (?P<f>\d+) food(?:,| and) (?P<c>\d+) coin", body)
            fc = re.search(r" Food costs (?P<p>\d+) coin", body)
            poor = " You have too little coin to buy food." in body
            if not nb or not fc:
                return self.bad("occasion", "hunger_unread", m.group(0).strip(), ctx, "no Hunger, carry or price line")
            hu, f, c, p = (int(x) for x in (nb.group("hu"), nb.group("f"), nb.group("c"), fc.group("p")))
            if f != 0 or (c >= p) != coin_ok or poor == coin_ok:
                return self.bad("occasion", "hunger", m.group(0).strip(), ctx,
                                f"the section: {f} food, {c} coin, price {p}, too-little-coin line {poor}")
            if self.live is None:
                return self.cov.update(["occasion/hunger_state_unread"])
            a, sim = self.live.state["agents"][h], self.live
            trigger = 550 + a["cognition"]["deliberation_threshold"] // 3
            if (a["needs"]["hunger"], a["inv"]["food"], a["inv"]["coin"], sim._price()) != (hu, f, c, p) \
                    or hu < trigger:
                return self.bad("occasion", "hunger_state", m.group(0).strip(), ctx,
                                f"state: hunger {a['needs']['hunger']} (trigger {trigger}), {a['inv']['food']} food, "
                                f"{a['inv']['coin']} coin, price {sim._price()}")
            return self.ok("occasion")
        self.cov["occasion/state_not_read"] += 1

    def hearsay_why(self, h, s, i):
        """What h heard of s, by the log, when h never met s: a thief named in gossip, a claim about s, s's request
        to come brought to h; else nothing heard either."""
        L = self.log
        if any(t < i for t, _ in L.gossip.get((h, f"thief:{s}"), [])):
            return "heard s is a thief (gossip)"
        kinds = sorted({L.ev[o].kind for (eid, o, hh, y, rl) in L.recv.get(h, ()) if eid < i and L.ev[o].actor == s})
        if any(tid < i for tid, _ in L.deliver.get((h, s), [])):
            return "s's request brought by a tell" + (f"; claims about s from {kinds}" if kinds else "")
        if kinds:
            return f"claims about s from {kinds}"
        return "nothing heard of s either"

    def names_listed(self, s):
        return [self.log.ids[n] for n in re.findall(self.NM, s)]

    def refusals(self, h, s, t, i):
        """talk-1 refusals today: a no to a move (chip) answer, counted as _settle_talk counts them; typed lines never
        refuse. None where a no's withheld reason can't be read."""
        L, n = self.log, 0
        for tt in range((t // TPD) * TPD, t + 1):
            for e in L.evs(tt, i, ("reply",)):
                if e.actor == h and e.data.get("with") == s and e.data.get("answer") == "no":
                    ans = next((L.ev[p] for p in e.parents if L.ev[p].kind == "mind_answer"), None)
                    deal = (ans.data.get("deal") or {}) if ans is not None else {}
                    if deal.get("move") in (None, "offer"):
                        continue
                    if deal.get("withheld") in ("food", "coin", "undecided", "apart", "wait", "price"):  # v3q: price
                        continue
                    n += 1
        return n

    def owed_fact(self, by, to, x, line, ctx):
        """"<what> <due said>" (or "when you next meet") of an open hand clause by `by` to `to`."""
        t, i = ctx["tick"], ctx["idx"]
        cs = self.open_hand(by, to, i)
        said = [f"{side_words(c['what'])} " + ("when you next meet" if c.get("owed") else cdue(c, c["due"], t)) for c in cs]
        if x in said or x == " and ".join(said):
            return self.ok("debt")
        if not cs:
            br = self.unmended(by, to, i)
            return self.bad("debt", "owed_but_none_open", line, ctx, f"unmended breaches {br}" if br else "nothing open")
        return self.bad("debt", "owed_differs", line, ctx, f"log: {said}")

    def tell_state(self, h, to, s, state, line, ctx):
        L, i = self.log, ctx["idx"]
        self.cov[f"tell/{state}" + ("_field" if line.startswith('"') else "")] += 1
        tells = [x for x in L.tells.get((h, to, s), []) if x < i]
        ends = [(e, k) for (e, k) in L.ends.get((h, to, s), []) if e < i]
        if state == "open":
            if len(tells) > len(ends):
                return self.ok("tell")
            return self.bad("tell", "open_but_ended" if tells else "open_but_never_taken", line, ctx,
                            f"tells {tells} ends {ends}")
        if len(tells) > len(ends):  # v4-7: R12 speaks of no one a tell is still open to (Claims._tell_ends: its
            # relays end only in a `told` or a `lapsed`), so neither "told" nor "never got to tell" while one is
            return self.bad("tell", f"{state}_but_open", line, ctx, f"tells {tells} ends {ends}")
        if any(k == state for e, k in ends):
            if ends[-1][1] != state:
                self.note_info("tell_end_not_latest", line, ctx, f"ends {ends}")
            return self.ok("tell")
        return self.bad("tell", f"{state}_but_no_{state}", line, ctx, f"tells {tells} ends {ends}")

    def come_fact(self, h, s, drawn, line, ctx, heard=False):
        self.cov[f"tell/come_{drawn}" + ("_field" if line.startswith('"') else "_heard" if heard else "")] += 1
        """A drawn request to come: a yes is a `come` by h to s not yet ended, or drawn again on a later told; a no
        is a told that carried s's request to h, with no `come` by h for it, since h's last sleep."""
        L, i = self.log, ctx["idx"]
        slept = max([x for x in L.sleeps.get(h, []) if x < i], default=-1)
        delivered = [(tid, tell) for (tid, tell) in L.deliver.get((h, s), []) if tid < i
                     and tell is not None and L.tell_ask.get(tell) == "come"]
        if drawn == "yes":
            comes = [c for c in L.comes.get((h, s), []) if c < i]
            open_ = [c for c in comes if L.come_end.get(c, (10 ** 12,))[0] >= i]
            vow = [cid for cid, rec in L.contracts.items() if cid < i and any(
                c["by"] == h and c["to"] == s and c["kind"] == "come" and c["state"] == "open" for c in rec["clauses"])]
            if open_ or vow or (comes and delivered and delivered[-1][0] > slept):
                return self.ok("tell")
            return self.bad("tell", "come_yes_no_come", line, ctx, f"comes {comes} delivered {delivered}")
        # v3p: a coming that was kept ends its yes, so a request told after it is drawn anew and may be a no
        came = max([L.come_end[c][0] for c in L.comes.get((h, s), []) if c in L.come_end and L.come_end[c][1] == "came"
                    and L.come_end[c][0] < i], default=-1)
        recent = [tid for tid, tell in delivered if tid > max(slept, came)]
        if not recent:
            return self.bad("tell", "come_no_not_asked", line, ctx, f"delivered {delivered} slept {slept} came {came}")
        comes = [c for c in L.comes.get((h, s), []) if recent[0] <= c < i]
        if comes:
            return self.bad("tell", "come_no_but_come", line, ctx, f"come {comes}")
        return self.ok("tell")

    def fields(self, h, kind, body, ctx, now=""):
        """The answer's first fields that state a fact: each message's state, the drawn come, what is owed."""
        if kind not in ("answer", "heard"):
            return
        L, i = self.log, ctx["idx"]
        line = next((x for x in body.split("\n") if x.startswith(f"For kind={kind}:")), "")
        for k, v in re.findall(r'"([^"]+)":"([^"|]+)"', line):
            m = re.match(rf"^(?P<s>{self.NM})'s message to (?P<w>{self.NM})$", k)
            if m:
                state = {"not yet told": "open", "told": "told", "never got to": "lapsed"}.get(v)
                if state is None:
                    self.bad("tell", "field_unparsed", f'"{k}":"{v}"', ctx)
                else:
                    self.tell_state(h, L.ids[m.group("w")], L.ids[m.group("s")], state, f'"{k}":"{v}"', ctx)
                continue
            if k == "you go to them":
                mm = re.match(rf"^no: I am not going to (?P<s>{self.NM}), now or later$", v)
                if v == "yes, when you have time of your own" or mm:
                    # whose request: the speaker of the answer, or the asker the listener's turn names
                    s = mm and L.ids[mm.group("s")]
                    if s is None:  # a listener's turn names the asker; an answer to the asker is to its speaker
                        sm = re.search(rf"(?P<s>{self.NM}) asks you to come to them", now) or \
                            re.search(rf"(?:^| )(?P<s>{self.NM}) said to you: \"", now)
                        s = L.ids[sm.group("s")] if sm else None
                    if s is None:
                        self.note_info("come_field_no_asker", f'"{k}":"{v}"', ctx)
                    else:
                        self.come_fact(h, s, "no" if mm else "yes", f'"{k}":"{v}"', ctx)
                continue
            if k == "owed to you":
                self.note_info("owed_field", f'"{k}":"{v}"', ctx)


class Mutator:
    """The checker's own test: lines of real prompts changed by one fact (a time, a day, a name, a number, a state),
    each checked as a fresh line against the same log. A checker that passes a changed line has no teeth for it.
    Changes are picked by a hash of the line, so a run is repeatable."""

    def __init__(self, log, every):
        self.chk = Checker(log)
        self.every = every
        self.n = 0
        self.tried = collections.Counter()
        self.caught = collections.Counter()
        self.missed = collections.defaultdict(list)
        names = sorted(log.names.values())
        self.names = names

    def _bad(self):
        return sum(v for (c, sub), v in self.chk.count.items() if sub != "lines")

    def _try(self, what, fn, *x):
        before = self._bad()
        self.chk.cache.clear()
        self.chk.seen.clear()
        fn(*x)
        self.tried[what] += 1
        if self._bad() > before:
            self.caught[what] += 1
        elif len(self.missed[what]) < 8:
            self.missed[what].append(repr(x[1:4])[:300])

    def _h(self, s):
        return int(hashlib.sha256(s.encode()).hexdigest()[:8], 16)

    def _swap_name(self, s):
        """The first full name in s turned into another villager's."""
        L = self.chk.log
        m = re.search(self.chk.NM, s)
        if not m:
            return None
        others = [n for n in self.names if n != m.group(0) and n not in s]
        new = others[self._h(s) % len(others)]
        return s[:m.start()] + new + s[m.end():]

    def tw_variants(self, s):
        """v4-7: a sentence of a two-way promise changed by one fact: its clock hour, its day, the home it names,
        its verb."""
        out = []
        h = re.search(r"at (\d\d):00 ", s)
        if h:
            out.append(("tw/hour", s[:h.start(1)] + f"{(int(h.group(1)) + 1) % 24:02d}" + s[h.end(1):]))
        d = re.search(r"\b(today|tomorrow)\b|on Day (\d+)", s)
        if d and (h or "'s home" in s or "come and see" in s):
            new = {"today": "tomorrow", "tomorrow": "today"}.get(d.group(1)) if d.group(1) else f"on Day {int(d.group(2)) + 1}"
            out.append(("tw/day", s[:d.start()] + new + s[d.end():]))
        o = re.search(rf"at ({self.chk.NM})'s home", s)
        if o:
            others = [n for n in self.names if n != o.group(1)]
            out.append(("tw/home", s[:o.start(1)] + others[self._h(s) % len(others)] + s[o.end(1):]))
        v = re.search(r"promised to (meet|come and see) ", s)
        if v:
            out.append(("tw/verb", s[:v.start(1)] + ("come and see" if v.group(1) == "meet" else "meet") + s[v.end(1):]))
        return out

    def tw_plants(self, body, agent, kind, ctx):
        """v4-7: an answer tail's two-way sentences changed, dropped, or added where the log holds none."""
        C = self.chk
        sp = re.search(rf"(?:^| )({C.NM}) said to you: \"", body)
        tc = re.search(rf" ({C.NM}) promised to (?:meet|come and see) you [^.]+?\.(?= |$)", body)
        if tc:
            line = tc.group(0)
            for fam, new in self.tw_variants(line):
                self._try(fam.replace("tw/", "tw/come_"), C.tail, agent, kind, body.replace(line, new, 1), ctx)
            self._try("tw/come_dropped", C.tail, agent, kind, body.replace(line, "", 1), ctx)
        elif sp and f"{sp.group(1)} owes you nothing." in body:
            self._try("tw/come_added", C.tail, agent, kind, body.replace(
                f"{sp.group(1)} owes you nothing.", f"{sp.group(1)} owes you nothing. {sp.group(1)} promised to meet "
                f"you at the market at 15:00 tomorrow.", 1), ctx)
        tu = re.search(rf" What ({C.NM}) just promised you holds nothing: ([^.]+)\.(?= |$)", body)
        if tu:
            whys = [w for w in TW_WHY.values() if w and w != tu.group(2)]
            self._try("tw/unheld_why", C.tail, agent, kind, body.replace(
                tu.group(0), f" What {tu.group(1)} just promised you holds nothing: {whys[self._h(body) % len(whys)]}.", 1), ctx)
            gone = body.replace(tu.group(0), "", 1)
            rec = re.search(r" Today you have given .+? \d+ food and refused them \d+ times\.", gone)
            if rec and not gone[rec.end():].startswith(" Nothing else changes hands in this talk."):
                self._try("tw/unheld_dropped", C.tail, agent, kind, gone, ctx)
        elif sp and f" Today you have given {sp.group(1)} " in body:
            rec = re.search(r" Today you have given .+? \d+ food and refused them \d+ times\.", body)
            if rec and not body[rec.end():].startswith(" Nothing else changes hands in this talk."):
                self._try("tw/unheld_added", C.tail, agent, kind, body[:rec.end()] + f" What {sp.group(1)} just "
                          "promised you holds nothing: that hour has already passed." + body[rec.end():], ctx)

    def sayback_variants(self, s):
        """v4-10, R4: a line said back changed by one fact: its place, its day, its part of the day, its goods."""
        out = []
        pl = next((p for p in PLAN_PLACES.values() if f" {p}" in s), None)
        if pl:
            others = [p for p in PLAN_PLACES.values() if p != pl]
            out.append(("sayback/place", s.replace(pl, others[self._h(s) % len(others)], 1)))
        elif "come and find you" in s:
            out.append(("sayback/place", s.replace("come and find you", "meet you at the plaza", 1)))
        else:
            g = re.match(r"^Then I'll bring you (\d+ \w+(?:, \d+ \w+)*(?: and \d+ \w+)?) ", s)
            if g:
                out.append(("sayback/place", s[:g.end(1)] + " at the plaza" + s[g.end(1):]))
        for a, b in (("the day after tomorrow", "tomorrow"), ("tomorrow morning", "this morning"),
                     ("this morning", "tomorrow morning"), ("tomorrow afternoon", "this afternoon"),
                     ("this afternoon", "tomorrow afternoon"), ("tomorrow night", "tonight"), ("tonight", "tomorrow night"),
                     (" tomorrow.", " today."), (" today.", " tomorrow.")):
            if a in s:
                out.append(("sayback/day", s.replace(a, b, 1)))
                break
        else:
            d = re.search(r"on Day (\d+)", s)
            if d:
                out.append(("sayback/day", s[:d.start(1)] + str(int(d.group(1)) + 1) + s[d.end(1):]))
        for a, b in (("right away", "at dusk today"), ("at dusk", "at noon"), ("at noon", "at dusk"), ("morning", "afternoon"),
                     ("afternoon", "morning"), ("tonight", "this afternoon"), ("night", "morning"), ("by bedtime", "by dusk"),
                     ("by dusk", "by noon"), ("by noon", "by dusk")):
            if a in s:
                out.append(("sayback/part", s.replace(a, b, 1)))
                break
        g = re.search(r"bring you (\d+) (\w+)", s)
        if g:
            out.append(("sayback/goods_number", s[:g.start(1)] + str(int(g.group(1)) + 1) + s[g.end(1):]))
            out.append(("sayback/goods_kind", s[:g.start(2)] + ("coin" if g.group(2) == "food" else "food") + s[g.end(2):]))
        return [(f, x) for f, x in out if x != s]

    def refused_note_variants(self, s):
        """refgift: a refused gift's note changed by one fact: its reason, its count, its good."""
        out = []
        for a, b in ((" but didn't have it to hand over", ", but I had left before it was handed over"),
                     (" but had none to hand over", ", but I had fallen asleep before it was handed over"),
                     (", but I had left before", ", but I had fallen asleep before"),
                     (", but I had fallen asleep before", ", but I had left before")):
            if a in s:
                out.append(("refused/note_why", s.replace(a, b, 1)))
                break
        n = re.search(r" offered me (\d+) ", s)
        if n:
            out.append(("refused/note_number", s[:n.start(1)] + str(int(n.group(1)) + 1) + s[n.end(1):]))
        g = re.search(r" (food|coin)\b", s)
        if g:
            out.append(("refused/note_good", s[:g.start(1)] + ("coin" if g.group(1) == "food" else "food") + s[g.end(1):]))
        return [(f, x) for f, x in out if x != s]

    def refused_claim_variants(self, s):
        """refgift: a claim's outcome dropped, turned or its count changed (a sentence with one), or added (one
        ending at its quote)."""
        mo = self.chk.OUT_RX.match(s)
        if mo:
            alt = ("but nothing changed hands" if mo.group("x") != "but nothing changed hands"
                   else "but had no food to hand over, so nothing changed hands")
            out = [("refused/claim_dropped", mo.group("s")), ("refused/claim_turned", f"{mo.group('s')}, {alt}")]
            n = re.search(r"didn't have the (\d+) ", mo.group("x"))
            if n:
                out.append(("refused/claim_number", mo.group("s") + ", " + mo.group("x").replace(
                    n.group(0), f"didn't have the {int(n.group(1)) + 1} ", 1)))
            return out
        return [("refused/claim_added", s + ", but nothing changed hands")] if s.endswith('"') else []

    def quote_plants(self):
        """quote-apart: each no-sale end of a quote the log reads right, its why turned: "not together" to "declined"
        (quote/apart_lost), "declined" or "not taken" to "not together" (quote/apart_made), read by the same rule."""
        C = self.chk
        L = C.log
        L.sync(len(L.ev))
        asks = {e.id: e for e in L.ev if e.kind == "ask" and e.data.get("action") == "sell_to"}
        for x in L.ev:
            if x.kind != "receipt" or x.data.get("action") != "sell_to":
                continue
            cited = [p for p in x.parents if p in asks]
            if len(cited) != 1 or C.quote_end_bad(asks[cited[0]], x) is not None:
                continue
            lost = x.data.get("why") == "not together"
            fam, why = ("quote/apart_lost", "declined") if lost else ("quote/apart_made", "not together")
            y = SimpleNamespace(kind=x.kind, id=x.id, tick=x.tick, actor=x.actor, parents=list(x.parents),
                                data={**x.data, "why": why})
            self.tried[fam] += 1
            if C.quote_end_bad(asks[cited[0]], y) is not None:
                self.caught[fam] += 1
            elif len(self.missed[fam]) < 8:
                self.missed[fam].append(repr((x.id, why))[:300])

    def sayback_plants(self):
        """v4-10, R4: each true line said back in the world, its words changed by one fact (sayback_variants), its
        place in the log moved, or said to the wrong one, read by the same rule as the world's lines."""
        C = self.chk
        L = C.log
        L.sync(len(L.ev))
        held = set()
        for e in L.ev:
            if e.kind == "possess":
                held.add(e.data.get("agent"))
            elif e.kind == "release":
                held.discard(e.data.get("agent"))
            elif e.kind == "voiced" and e.data.get("turn") == "sayback" and C.sayback_bad(e, e.data.get("says"), held) is None:
                x = dict(kind=e.kind, id=e.id, tick=e.tick, actor=e.actor, parents=list(e.parents), data=dict(e.data))
                pl = [(fam, e, new) for fam, new in self.sayback_variants(e.data["says"])]
                pl += [("sayback/order", SimpleNamespace(**{**x, "id": e.id + 1}), e.data["says"]),
                       ("sayback/who", SimpleNamespace(**{**x, "data": {**e.data, "to": e.actor}}), e.data["says"])]
                for fam, y, new in pl:
                    self.tried[fam] += 1
                    if C.sayback_bad(y, new, held) is not None:
                        self.caught[fam] += 1
                    elif len(self.missed[fam]) < 8:
                        self.missed[fam].append(repr((e.id, new))[:300])

    def lately_plants(self, secs, agent, kind, ctx):
        """v4-10: a "# Lately with" section changed: its oldest line dropped, two lines swapped, a line's speaker, time
        or words changed, a line of today added, and the section dropped from an answer."""
        C = self.chk
        heads = [x for x in secs if x.startswith("# Lately with ")]
        if not heads:
            return
        head = heads[0]
        body = secs[head][0]
        lines = body.split("\n")
        nm = head[len("# Lately with "):]
        pl = [("lately/dropped", "\n".join(lines[1:]))] if len(lines) > 1 else []
        if len(lines) > 1:
            pl.append(("lately/order", "\n".join(lines[1:2] + lines[:1] + lines[2:])))
        j = self._h(body) % len(lines)
        mx = re.match(r'^- day (\d+) (\d\d):(\d\d) (.+?): "(.*)"$', lines[j])
        if mx:
            x = lines[j]
            t = tick_of(int(mx.group(1)), int(mx.group(2)), int(mx.group(3)))
            t2 = t - 1 if t % TPD else t + 1
            for fam, y in (("lately/who", x[:mx.start(4)] + ("I" if mx.group(4) != "I" else nm) + x[mx.end(4):]),
                           ("lately/time", f'- day {t2 // TPD + 1} {hm(t2)} {mx.group(4)}: "{mx.group(5)}"'),
                           ("lately/words", x[:mx.start(5)] + "Not " + mx.group(5) + x[mx.end(5):])):
                pl.append((fam, "\n".join(lines[:j] + [y] + lines[j + 1:])))
        pl.append(("lately/added", body + f'\n- day {ctx["tick"] // TPD + 1} {hm(ctx["tick"])} I: "Good to see you."'))
        for fam, new in pl:
            if new != body:
                self._try(fam, C.lately, agent, head, new, ctx)
        if kind == "answer":
            self._try("lately/section_dropped", C.lately_presence, agent, kind,
                      {k: v for k, v in secs.items() if k != head}, ctx)

    def wants_plants(self, body, agent, kind, c2):
        """v4-7-wants: a wanting turn's why-line changed by one fact."""
        C = self.chk
        wa = re.search(r"\nWhy it is your turn: about \S+ \S+, you meant to: (.+) \(set (today at (\d\d):(\d\d)|yesterday|"
                       r"on Day (\d+))\)", body)
        if wa:
            self._try("life/aim_words", C.life, agent, kind, body.replace(
                f"you meant to: {wa.group(1)} (set", f"you meant to: {wa.group(1)} soon (set", 1), c2)
            alt = (f"today at {(int(wa.group(3)) + 1) % 24:02d}:{wa.group(4)}" if wa.group(3) else
                   "today at 12:00" if wa.group(2) == "yesterday" else f"on Day {int(wa.group(5)) + 1}")
            self._try("life/aim_when", C.life, agent, kind, body.replace(f"(set {wa.group(2)})", f"(set {alt})", 1), c2)
        hw = re.search(r"\nHere with you: (.*)\n", body)
        wh = re.search(r"\nWhy it is your turn: .+?(, and (\S+ \S+) is here with you|\. (\S+ \S+) is not here; you could go "
                       r"and find them)\.\n", body)
        if wh and (hw.group(1) if hw else "").count("(") < 12:
            n = wh.group(2) or wh.group(3)
            alt = f". {n} is not here; you could go and find them" if wh.group(2) else f", and {n} is here with you"
            self._try("life/want_where", C.life, agent, kind, body.replace(wh.group(1) + ".\n", alt + ".\n", 1), c2)
        pr = re.search(r"\nWhy it is your turn: \S+ \S+, whom you (are fond of|like|can't stand|dislike|care about), "
                       r"is here\.\n", body)
        if pr:
            alt = {"are fond of": "dislike", "like": "can't stand", "can't stand": "like", "dislike": "are fond of",
                   "care about": "can't stand"}[pr.group(1)]
            self._try("life/person_rel", C.life, agent, kind, body.replace(f", whom you {pr.group(1)}, is here",
                                                                           f", whom you {alt}, is here", 1), c2)
        nd = re.search(r"\nWhy it is your turn: (you are hungry with no food, and carry enough coin to buy some|you are "
                       r"hungry and have no food|you are tired|you feel lonely)\.\n", body)
        if nd:
            alt = {"you are hungry with no food, and carry enough coin to buy some": "you are hungry and have no food",
                   "you are hungry and have no food": "you are hungry with no food, and carry enough coin to buy some",
                   "you are tired": "you feel lonely", "you feel lonely": "you are tired"}[nd.group(1)]
            self._try("life/need", C.life, agent, kind, body.replace(nd.group(1), alt, 1), c2)
        pm = re.search(r"\nWhy it is your turn: you promised (.+), and whether you keep your word is up to you\.\n", body)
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
        gv = re.search(r"\nWhy it is your turn: \S+ \S+ gave you (\d+) ", body)
        if gv:
            self._try("life/impulse_detail", C.life, agent, kind, body.replace(
                gv.group(0), gv.group(0).replace(f" {gv.group(1)} ", f" {int(gv.group(1)) + 1} ", 1), 1), c2)

    def interp_run(self, prompt, sp, li, eid, tick, idx):
        """v4-7: interpret's prompt changed by one fact: its clock, "now", the listener, the line, an earlier line,
        a home on its list, and a standing line's hour, its loss, or one the log doesn't hold."""
        C = self.chk
        L = C.log
        sn, ln = L.names[sp], L.names[li]
        pl = []
        m = re.search(r"It is Day \d+, (\d\d):", prompt)
        if m:
            pl.append(("interp/clock", prompt[:m.start(1)] + f"{(int(m.group(1)) + 1) % 24:02d}" + prompt[m.end(1):]))
        m = re.search(r"now, right away or at once is (\d+)\.", prompt)
        if m:
            pl.append(("interp/now", prompt[:m.start(1)] + str((int(m.group(1)) + 1) % 24) + prompt[m.end(1):]))
        others = [n for n in self.names if n not in (sn, ln)]
        other = others[self._h(prompt) % len(others)]
        pl.append(("interp/who", prompt.replace(f"{sn} and {ln} are talking", f"{sn} and {other} are talking", 1)))
        m = re.search(r'\n\n.+? says to .+?: "(.*)"\n\nWhat does', prompt, re.S)
        if m:
            pl.append(("interp/line", prompt[:m.start(1)] + "Not " + m.group(1)[4:] + prompt[m.end(1):]
                       if m.group(1)[4:] != m.group(1)[:-4] else prompt[:m.start(1)] + m.group(1) + " Not." + prompt[m.end(1):]))
        pl.append(("interp/where", prompt.replace(f"|{ln}'s home|", f"|{other}'s home|", 1)))
        m = re.search(r"\nEarlier between them:\n(.*?)\nWhat stands between them now:\n", prompt, re.S)
        if m and m.group(1) != "(nothing yet)":
            lines = m.group(1).split("\n")
            pl.append(("interp/earlier_dropped", prompt[:m.start(1)] + ("\n".join(lines[1:]) or "(nothing yet)")
                       + prompt[m.end(1):]))
            w = re.match(r"(.+?): ", lines[-1])
            if w:
                swap = ln if w.group(1) == sn else sn
                pl.append(("interp/earlier_who", prompt[:m.start(1)] + "\n".join(lines[:-1] + [swap + lines[-1][len(w.group(1)):]])
                           + prompt[m.end(1):]))
        m = re.search(r"\nWhat stands between them now:\n(.*?)\n\n", prompt, re.S)
        if m:
            st = m.group(1).split("\n")
            if st != ["- Nothing."]:
                pl.append(("interp/stands_dropped", prompt[:m.start(1)] + ("\n".join(st[1:]) or "- Nothing.") + prompt[m.end(1):]))
                for x in st:
                    for fam, new in self.tw_variants(x):
                        pl.append(("interp/stands_" + fam[3:], prompt[:m.start(1)] + m.group(1).replace(x, new, 1)
                                   + prompt[m.end(1):]))
                    hx = re.search(r" at (\d\d):00\. It still stands\.$", x)
                    if hx:
                        pl.append(("interp/stands_hour", prompt[:m.start(1)] + m.group(1).replace(
                            x, x[:hx.start(1)] + f"{(int(hx.group(1)) + 1) % 24:02d}" + x[hx.end(1):], 1) + prompt[m.end(1):]))
                    break
            else:
                pl.append(("interp/stands_added", prompt[:m.start(1)] + f"- {sn} promised to come and see {ln} tomorrow. "
                           "It still stands." + prompt[m.end(1):]))
        for fam, new in pl:
            if new != prompt:
                self._try(fam, C.interp_check, new, sp, li, eid, tick, idx)

    def _bump_num(self, s):
        m = re.search(r"(?<![:\d])(\d+)(?![:\d])", s)
        if not m:
            return None
        return s[:m.start()] + str(int(m.group(1)) + 1) + s[m.end():]

    def days_plants(self, prompt, agent, kind, tick, idx, nd):
        """Remembered days: the prompt as built changed by one fact of its days, each read whole (Checker.check): a
        lead's day word (today for yesterday, or back), a lead the stake-less way, two of Earlier's lines out of order,
        a core outcome's day word, a told line's day word. Lately's lines too (v4-10 reads them)."""
        C = self.chk
        whole = lambda p, *why: C.check(p, agent, kind, tick, idx)
        lines, h = prompt.split("\n"), self._h(prompt + "days")
        head, where = None, {}
        for j, x in enumerate(lines):
            if x.startswith("# "):
                head = x
            elif head in DAYS_HEADS or (head or "").startswith("# Lately with"):
                where[j] = head
        named = [j for j, hd in where.items() if hd != "# What I've been told" and DAYS_NAMED.match(lines[j])
                 and DAYS_NAMED.match(lines[j]).group(2) is None]
        if named:
            j = named[h % len(named)]
            m = DAYS_NAMED.match(lines[j])
            new = "today" if m.group(1) == "yesterday" else "yesterday"
            rest = lines[j][m.end(1):]
            self._try("days/label", whole, "\n".join(lines[:j] + [f"- {new}{rest}"] + lines[j + 1:]), lines[j])
            d = C.day_of(m.group(1), None, nd)
            self._try("days/old_lead", whole, "\n".join(lines[:j] + [f"- day {d}{rest}"] + lines[j + 1:]), lines[j])
        ear = [j for j, hd in where.items() if hd == "# Earlier"]
        keys = {j: (C.day_of(m.group(1), m.group(2), nd), m.group(3), m.group(4))
                for j in ear for m in [DAYS_NAMED.match(lines[j])] if m}
        pairs = [j for j in ear if j in keys and j + 1 in keys and keys[j] != keys[j + 1]]
        if pairs:
            j = pairs[h % len(pairs)]
            self._try("days/order", whole, "\n".join(lines[:j] + [lines[j + 1], lines[j]] + lines[j + 2:]), lines[j])
        outs = [j for j, hd in where.items() if hd == "# Core memories" and CORE_OUT.search(lines[j])
                and re.search(r"\b(today|yesterday) at \d\d:\d\d", CORE_OUT.search(lines[j]).group(1))]
        if outs:
            j = outs[h % len(outs)]
            o = CORE_OUT.search(lines[j])
            said = re.sub(r"\b(today|yesterday)( at \d\d:\d\d)",
                          lambda a: ("yesterday" if a.group(1) == "today" else "today") + a.group(2), o.group(1), 1)
            self._try("days/outcome", whole, "\n".join(lines[:j] + [lines[j][:o.start(1)] + said + lines[j][o.end(1):]]
                                                       + lines[j + 1:]), lines[j])
        tolds = [j for j, hd in where.items() if hd == "# What I've been told" and DAYS_TOLD.match(lines[j])
                 and DAYS_TOLD.match(lines[j]).group(2) is None]
        if tolds:
            j = tolds[h % len(tolds)]
            m = DAYS_TOLD.match(lines[j])
            new = "Today" if m.group(1) == "Yesterday" else "Yesterday"
            self._try("days/told", whole, "\n".join(lines[:j] + [f"- {new}: {lines[j][m.end():]}"] + lines[j + 1:]),
                      lines[j])

    def run(self, prompt, agent, kind, tick, idx):
        self.n += 1
        if self.n % self.every:
            return
        C = self.chk
        C.log.sync(idx)
        ctx = {"agent": agent, "kind": kind, "tick": tick, "idx": idx}
        secs = {}
        for sec in re.split(r"\n\n(?=# )", prompt):
            head, _, body = sec.partition("\n")
            secs.setdefault(head, []).append(body)
        if C.log.days:  # remembered days: its plants on the prompt as built, then the sections as the plants below know them
            self.days_plants(prompt, agent, kind, tick, idx, tick // TPD + 1)
            secs = C.days_back(agent, kind, secs, tick // TPD + 1, idx, tick)
        nd = tick // TPD + 1
        # v4-4-core: a core section's outcome clauses, and a dawn's About blocks
        cbody = next(iter(secs.get("# Core memories", [])), "")
        if "What came of it: " in cbody:
            cl = cbody.split("\n")
            j = next(k for k, x in enumerate(cl) if "What came of it: " in x)
            line = cl[j]
            head, _, said = line.partition(" (What came of it: ")
            for fam, new in (("core/outcome_name", self._swap_name(said)), ("core/outcome_number", self._bump_num(said)),
                             ("core/outcome_time", re.sub(r"at (\d\d):", lambda m: f"at {(int(m.group(1)) + 1) % 24:02d}:", said, 1)
                              if re.search(r"at \d\d:", said) else None),
                             ("core/outcome_state", said.replace("still owes me", "paid me", 1) if "still owes me" in said
                              else said.replace(" paid ", " still owes ", 1) if " paid " in said
                              else said.replace("broke this promise", "kept this promise", 1)),
                             ("core/outcome_dropped", None)):
                if fam != "core/outcome_dropped" and (new is None or new == said):
                    continue
                cl2 = list(cl)
                cl2[j] = head if fam == "core/outcome_dropped" else f"{head} (What came of it: {new}"
                self._try(fam, C.core_outcomes, agent, "\n".join(cl2), ctx)
        if cbody:
            cl = cbody.split("\n")
            k = next((k for k, x in enumerate(cl) if x and "What came of it: " not in x), None)
            if k is not None:
                cl2 = list(cl)
                cl2[k] = cl[k] + " (What came of it: I still owe me 1 coin by noon today.)"
                self._try("core/outcome_added", C.core_outcomes, agent, "\n".join(cl2), ctx)
        fbody = next(iter(secs.get("# How I feel", [])), "")
        if kind == "dawn" and fbody.startswith("About "):
            fl = fbody.split("\n")
            n = 2 if len(fl) > 1 and fl[1].startswith("Why: ") else 1
            self._try("feel/dawn_dropped", C.feel, agent, kind, "\n".join(fl[n:]), ctx, secs)
        exp = C.own_expected(agent, idx, tick) if kind == "answer" else []
        nown = min(len(exp), OWN["cap"]) + (len(exp) > OWN["cap"]) if OWN["acts"] and exp else 0
        tday = [x for b in secs.get("# Today", []) for x in b.split("\n") if x]
        mine, plant = [], []  # 3a: today's own lines in Today, which the note plants leave to own_check
        if OWN["acts"] and exp and C.log.own_today:
            want3, _ = C.own_today_block(agent, idx, tick, tday)
            nown = len(want3)
            for t, x, quiet, worded in C.own_today_expected(agent, idx, tick):
                ln = f"- {hm(t)} {x}"
                if t // TPD == tick // TPD and ln in tday and ln not in mine:
                    mine.append(ln)
                    if not worded:  # its line is its note's or its own: read in these words alone
                        plant.append(ln)
        for head in ("# Today", "# Earlier"):
            lines = [x for b in secs.get(head, []) for x in b.split("\n") if x]
            if head == "# Earlier":
                lines = lines[nown:]  # v3f: the own-act block is changed below, as a block
            elif mine:
                lines = [x for x in lines if x not in mine]  # 3a: as are today's own lines
            if not lines:
                continue
            line = lines[self._h(prompt + head) % len(lines)]
            m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*)$", line)
            if not m:
                continue
            day = int(m.group(1)) if m.group(1) else nd
            hh, mm, text = int(m.group(2)), int(m.group(3)), m.group(4)
            if "woke up" in text:
                continue
            tag = "note" if head == "# Today" else "earlier"
            t = tick_of(day, hh, mm)
            sh = -1 if t - 6 >= 0 else 1
            self._try(tag + "/time", C.note, "note", agent, text, day, hh + sh, mm, ctx)
            if day > 1:
                self._try(tag + "/day", C.note, "note", agent, text, day - 1, hh, mm, ctx)
            sw = self._swap_name(text)
            if sw:
                self._try(tag + "/name", C.note, "note", agent, sw, day, hh, mm, ctx)
            bn = self._bump_num(text)
            if bn:
                self._try(tag + "/number", C.note, "note", agent, bn, day, hh, mm, ctx)
        for head in ("# Today", "# Earlier"):  # v4-7, two-way: a note of a promise with a clock hour or a home
            for line in [x for b in secs.get(head, []) for x in b.split("\n") if x][nown if head == "# Earlier" else 0:]:
                m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*)$", line)
                if not m or not re.search(r"promised|as I promised", m.group(4)):
                    continue
                day, hh, mm, text = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3)), m.group(4)
                for fam, new in self.tw_variants(text):
                    self._try(fam, C.note, "note", agent, new, day, hh, mm, ctx)
                break
        for head in ("# Today", "# Earlier"):  # v4-10, R4: a note quoting a line said back, changed by one fact
            for line in [x for b in secs.get(head, []) for x in b.split("\n") if x][nown if head == "# Earlier" else 0:]:
                m = re.match(r'^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*?: ")(Then I\'ll [^"]*)"$', line)
                if not m:
                    continue
                day, hh, mm = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3))
                for fam, new in self.sayback_variants(m.group(5)):
                    self._try(fam.replace("sayback/", "sayback_note/"), C.note, "note", agent, m.group(4) + new + '"',
                              day, hh, mm, ctx)
                break
        self.lately_plants(secs, agent, kind, ctx)  # v4-10
        for head in ("# Today", "# Earlier"):  # v4-11, Part B: a note of a give toward a debt, its still-owed amount and
            for line in [x for b in secs.get(head, []) for x in b.split("\n") if x][nown if head == "# Earlier" else 0:]:
                m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*)$", line)  # "the last of"/"the rest of"
                if not m or not re.search(r"still owe|the last of the|the rest of the", m.group(4)):
                    continue
                day, hh, mm, text = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3)), m.group(4)
                st = re.search(r"still owe(?:s)? (?:them |me |you )?(\d+) ", text) or re.search(r"the (\d+) \w+ (?:I|they) still owed", text) \
                    or re.search(r"over the (\d+) \w+ still owed", text)
                if st:
                    self._try("paid/still", C.note, "note", agent, text[:st.start(1)] + str(int(st.group(1)) + 1) + text[st.end(1):],
                              day, hh, mm, ctx)
                for a_, b_ in (("the last of the", "the rest of the"), ("the rest of the", "the last of the")):
                    if a_ in text:
                        self._try("paid/how", C.note, "note", agent, text.replace(a_, b_, 1), day, hh, mm, ctx)
                        break
        for head in ("# Today", "# Earlier"):  # aim_on: a note of an intention ended settled, its side turned or its words
            for line in [x for b in secs.get(head, []) for x in b.split("\n") if x][nown if head == "# Earlier" else 0:]:
                m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (I owe (.+) nothing now|(.+) owes me nothing now)"
                             r"(; I no longer mean to: )(.+)$", line)
                if not m:
                    continue
                day, hh, mm = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3))
                turned = f"{m.group(5)} owes me nothing now" if m.group(5) else f"I owe {m.group(6)} nothing now"
                self._try("aimon/note_side", C.note, "note", agent, turned + m.group(7) + m.group(8), day, hh, mm, ctx)
                self._try("aimon/note_words", C.note, "note", agent, m.group(4) + m.group(7) + "not " + m.group(8),
                          day, hh, mm, ctx)
                break
        for head in ("# Today", "# Earlier"):  # aim_comes: a note of an intention ended once its promise was over,
            for line in [x for b in secs.get(head, []) for x in b.split("\n") if x][nown if head == "# Earlier" else 0:]:
                m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (my promise to come to (.+) is over|(.+)'s promise "
                             r"to come to me is over)(; I no longer mean to: )(.+)$", line)  # its side turned or its words
                if not m:
                    continue
                day, hh, mm = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3))
                turned = (f"{m.group(5)}'s promise to come to me is over" if m.group(5)
                          else f"my promise to come to {m.group(6)} is over")
                self._try("aimcomes/note_side", C.note, "note", agent, turned + m.group(7) + m.group(8), day, hh, mm, ctx)
                self._try("aimcomes/note_words", C.note, "note", agent, m.group(4) + m.group(7) + "not " + m.group(8),
                          day, hh, mm, ctx)
                break
        if REFUSED["on"]:  # refgift: a refused gift's note turned, or added where none was refused; a claim's outcome
            L = C.log  # dropped, turned, its count changed, or added (in "# What I've been told" and in a "told me" note)
            for head in ("# Today", "# Earlier"):
                notes = [x for b in secs.get(head, []) for x in b.split("\n") if x][nown if head == "# Earlier" else 0:]
                for line in notes:
                    m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.+ offered me .+\. Nothing changed hands\.)$", line)
                    if not m:
                        continue
                    day, hh, mm = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3))
                    for fam, new in self.refused_note_variants(m.group(4)):
                        self._try(fam, C.note, "note", agent, new, day, hh, mm, ctx)
                    break
                for line in notes:
                    m = re.match(rf'^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) ({C.NM}) said to me: "', line)
                    if not m:
                        continue
                    day, hh, mm = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3))
                    a_, t_ = L.ids.get(m.group(4)), tick_of(day, hh, mm)
                    if any(r[6] == a_ and r[7] == agent and L.ev[r[0]].tick == t_ for r in L.gift_refused):
                        continue  # a gift of this line's tick was refused: the note planted could be true
                    self._try("refused/note_added", C.note, "note", agent, f"{m.group(4)} offered me 1 food but didn't "
                              "have it to hand over. Nothing changed hands.", day, hh, mm, ctx)
                    break
                for line in notes:
                    m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) ((?:.+ told me|heard people say)\b.* said to .*)$", line)
                    if not m:
                        continue
                    day, hh, mm = int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3))
                    for fam, new in self.refused_claim_variants(m.group(4)):
                        self._try(fam.replace("refused/claim_", "refused/told_note_"), C.note, "note", agent, new,
                                  day, hh, mm, ctx)
                    break
            for line in [x for b in secs.get("# What I've been told", []) for x in b.split("\n") if x]:
                if " said to " not in line:
                    continue
                for fam, new in self.refused_claim_variants(line):
                    self._try(fam, C.told_line, agent, new, ctx)
                break
        if C.log.split:  # split: a note's or a supplier belief's good turned into the maker's other good
            swap = lambda x: re.sub(r"\b(hoe|axe)(s?)\b", lambda g: ("axe" if g.group(1) == "hoe" else "hoe") + g.group(2), x)
            for head in ("# Today", "# Earlier"):
                for line in [x for b in secs.get(head, []) for x in b.split("\n") if x][nown if head == "# Earlier" else 0:]:
                    m = re.match(r"^- (?:\[\d+\] )?(?:day (\d+) )?(\d\d):(\d\d) (.*)$", line)
                    if m and re.search(r"\b(?:hoe|axe)s?\b", m.group(4)) and '"' not in m.group(4):
                        self._try("note/good", C.note, "note", agent, swap(m.group(4)),
                                  int(m.group(1)) if m.group(1) else nd, int(m.group(2)), int(m.group(3)), ctx)
                        break
            for line in [x for b in secs.get("# What I believe", []) for x in b.split("\n") if x]:
                if re.match(r"^- supplier:(?:hoe|axe): ", line):
                    k, _, v = line.partition(": ")
                    self._try("belief/good", C.belief, agent, k + ": " + swap(v), ctx)
                    break
        lines = [x for b in secs.get("# What I've been told", []) for x in b.split("\n") if x]
        if lines:
            line = lines[self._h(prompt + "told") % len(lines)]
            m = re.match(r"^- Day (\d+): (.*)$", line)
            if m:
                d = int(m.group(1))
                self._try("claim/day", C.told_line, agent, f"- Day {d + 1 if d < nd else d - 1}: {m.group(2)}", ctx)
                body = m.group(2)
                cpos = body.find(": ") + 2 if " told me" in body.split(": ")[0] else 0
                sw = self._swap_name(body[cpos:])
                if sw:
                    self._try("claim/name", C.told_line, agent, f"- Day {d}: {body[:cpos]}{sw}", ctx)
                sw = self._swap_name(body) if cpos else None
                if sw:
                    self._try("claim/teller", C.told_line, agent, f"- Day {d}: {sw}", ctx)
                q = re.search(r': "(.+)"$', body)
                if q and len(q.group(1)) > 3:
                    self._try("claim/quote", C.told_line, agent, line.replace(q.group(1), "Nothing like it " + q.group(1)[4:]), ctx)
                bn = self._bump_num(body[cpos:])
                if bn and not q:
                    self._try("claim/number", C.told_line, agent, f"- Day {d}: {body[:cpos]}{bn}", ctx)
        for b in secs.get("# What I believe", []):
            for line in [x for x in b.split("\n") if x][:1]:
                sw = self._swap_name(line)
                if sw:
                    self._try("belief/name", C.belief, agent, sw, ctx)
            for line in [x for x in b.split("\n") if x]:  # v3f, record-lines (b): whom a heard word was broken to
                mv = re.search(rf" broke their word to (me|someone|{C.NM})(?= and paid late \(| \()", line)
                if not mv:
                    continue
                v = mv.group(1)
                alt = "someone" if v != "someone" else next(n for n in self.names if n not in line)
                self._try("belief/victim", C.belief, agent, line[:mv.start(1)] + alt + line[mv.end(1):], ctx)
                self._try("belief/victim_blank", C.belief, agent, line[:mv.start()] + " broke their word" + line[mv.end():],
                          ctx)
                for other in C.victim_others(agent, line, ctx["idx"])[:1]:  # v4-4: a claim behind it that didn't set it
                    self._try("belief/victim_other", C.belief, agent, line[:mv.start(1)] + other + line[mv.end(1):], ctx)
                break
        if plant:  # 3a: an own line of today in "# Today", read whole by own_check (not one whose note says it in
            # other words: a line of its time in other words is that note)
            j = self._h(prompt + "own_today") % len(plant)
            line, k = plant[j], tday.index(plant[j])

            def with_today(new, secs=secs, earlier=None):
                return {**secs, "# Today": ["\n".join(new)],
                        **({"# Earlier": ["\n".join(earlier)]} if earlier is not None else {})}
            md = re.match(r"^- (\d\d):(\d\d) (.*)$", line)
            if md:
                hh, text = int(md.group(1)), md.group(3)
                later = f"- {(hh + 1) % 24:02d}:{md.group(2)} {text}"
                self._try("own_today/time", C.own_check, agent, with_today(tday[:k] + [later] + tday[k + 1:]), ctx)
                sw = self._swap_name(line)
                if sw:
                    self._try("own_today/name", C.own_check, agent, with_today(tday[:k] + [sw] + tday[k + 1:]), ctx)
                lead = f"- {md.group(1)}:{md.group(2)} "
                self._try("own_today/drop", C.own_check, agent,
                          with_today([x for x in tday if not x.startswith(lead)]), ctx)
                self._try("own_today/twice", C.own_check, agent, with_today(tday[:k + 1] + [line] + tday[k + 1:]), ctx)
                rawe = [x for b in secs.get("# Earlier", []) for x in b.split("\n") if x]
                self._try("own_today/earlier", C.own_check, agent,
                          with_today(tday, earlier=[f"- day {tick // TPD + 1} {md.group(1)}:{md.group(2)} {text}"] + rawe),
                          ctx)
                other = next((x for x in tday[k + 1:] if not x.startswith(lead)), None)
                if other is not None:
                    rest = [x for x in tday if x != line]
                    self._try("own_today/order", C.own_check, agent, with_today(rest + [line]), ctx)
        if nown:  # v3f, record-lines (a): the own-act block at the head of "# Earlier", read whole
            raw = [x for b in secs.get("# Earlier", []) for x in b.split("\n") if x]
            nacts = min(len(exp), OWN["cap"])
            if C.log.own_today:  # 3a: the block holds yesterday's acts that Today doesn't show
                nacts = nown - (len(raw) >= nown and bool(re.match(r"^- And \d+ more\.$", raw[nown - 1])))

            def with_raw(new, secs=secs):
                return {**secs, "# Earlier": ["\n".join(new)]}
            j = self._h(prompt + "own") % nacts
            line = raw[j] if j < len(raw) else ""
            sw = self._swap_name(line)
            if sw:
                self._try("own/name", C.own_check, agent, with_raw(raw[:j] + [sw] + raw[j + 1:]), ctx)
            md = re.match(r"^- day (\d+) (\d\d):(\d\d) ", line)
            if md:
                hh = int(md.group(2))
                self._try("own/time", C.own_check, agent, with_raw(
                    raw[:j] + [f"- day {md.group(1)} {(hh + 1) % 24:02d}:{md.group(3)} " + line[md.end():]] + raw[j + 1:]), ctx)
                if int(md.group(1)) > 1:
                    self._try("own/day", C.own_check, agent, with_raw(
                        raw[:j] + [f"- day {int(md.group(1)) - 1} " + line[len(f"- day {md.group(1)} "):]] + raw[j + 1:]), ctx)
            self._try("own/drop", C.own_check, agent, with_raw(raw[:j] + raw[j + 1:]), ctx)
            if nacts >= 2 and raw[0] != raw[1]:
                self._try("own/order", C.own_check, agent, with_raw([raw[1], raw[0]] + raw[2:]), ctx)
            mm = re.match(r"^- And (\d+) more\.$", raw[nown - 1]) if len(raw) >= nown else None
            if mm:
                self._try("own/more", C.own_check, agent, with_raw(
                    raw[:nown - 1] + [f"- And {int(mm.group(1)) + 1} more."] + raw[nown:]), ctx)
        for b in secs.get("# People I know", []):
            for line in b.split("\n"):
                m = re.match(r"^(- .*: affinity -?\d+), (.+)$", line)
                if m:
                    alt = {"stole from me": "tried to rob me", "tried to rob me": "stole from me",
                           "broke their word to me": "paid me late", "paid me late": "broke their word to me"}.get(m.group(2))
                    if alt:
                        self._try("relnote/state", C.relnote, agent, f"{m.group(1)}, {alt}", ctx)
                    sw = self._swap_name(line)
                    if sw:
                        self._try("relnote/name", C.relnote, agent, sw, ctx)
                    break
        for b in secs.get("# My promises", [])[:1]:  # v3e: own-promises, read whole
            raw = [x for x in b.split("\n") if x]
            its = [j for j, x in enumerate(raw) if not re.match(r"^- And \d+ more\.$", x)]
            if not its:
                continue
            j = its[self._h(prompt + "promises") % len(its)]
            line = raw[j]

            def with_line(new, j=j, raw=raw):
                return "\n".join(raw[:j] + ([new] if new is not None else []) + raw[j + 1:])
            sw = self._swap_name(line)
            if sw:
                self._try("promise/name", C.promises, agent, with_line(sw), ctx)
            bn = self._bump_num(line)
            if bn:
                self._try("promise/number", C.promises, agent, with_line(bn), ctx)
            for a_, b_ in ((" today", " tomorrow"), (" tomorrow", " today")):
                if a_ in line:
                    self._try("promise/due", C.promises, agent, with_line(line.replace(a_, b_, 1)), ctx)
                    break
            self._try("promise/drop", C.promises, agent, with_line(None), ctx)
            if len(its) >= 2:
                a0, a1 = its[0], its[1]
                sw2 = list(raw)
                sw2[a0], sw2[a1] = raw[a1], raw[a0]
                if sw2 != raw:
                    self._try("promise/order", C.promises, agent, "\n".join(sw2), ctx)
            mm = re.match(r"^- And (\d+) more\.$", raw[-1])
            if mm:
                self._try("promise/more", C.promises, agent,
                          "\n".join(raw[:-1] + [f"- And {int(mm.group(1)) + 1} more."]), ctx)
            self._try("promise/section", C.promise_presence, agent, False, ctx)
        nowh = next((h for h in secs if h.startswith("# Now")), None)
        if nowh:
            body = secs[nowh][0]
            swaps = [(r" Today you have given (\S+ \S+) (\d+) food", lambda m: m.group(0).replace(
                        f" {m.group(2)} food", f" {int(m.group(2)) + 1} food"), "debt/given"),
                     (r" You have not yet told ", lambda m: " You told ", "tell/state"),
                     (r" You told (?=.+? what )", lambda m: " You have not yet told ", "tell/state"),
                     (r"You will: you go and find (\S+ \S+) when you next have time of your own\.",
                      lambda m: "You will not go, now or later.", "tell/come"),
                     (r"(\S+ \S+) asks you to come to them\. You will not go, now or later\.",
                      lambda m: f"{m.group(1)} asks you to come to them. You will: you go and find {m.group(1)} when you "
                      "next have time of your own.", "tell/come"),
                     (r" You owe (\S+ \S+) (\d+) ", lambda m: m.group(0).replace(f" {m.group(2)} ", f" {int(m.group(2)) + 1} "), "debt/owed"),
                     (r" (\S+ \S+) owes you (\d+) ", lambda m: m.group(0).replace(f" {m.group(2)} ", f" {int(m.group(2)) + 1} "), "debt/owed"),
                     (r" Every yes of yours was handed over at once, so you owe them nothing\.", None, "debt/nothing")]
            for rx, fn, what in swaps:
                mm = re.search(rx, body)
                if not mm:
                    continue
                if fn is None:
                    continue  # a true "owe nothing" has no one-word false twin; owe_nothing_but_open is tested live
                new = body[:mm.start()] + fn(mm) + body[mm.end():]
                self._try(what, C.tail, agent, kind, new, ctx)
            if kind == "answer":  # v4-7, two-way: the tail's comes and unheld lines
                self.tw_plants(body, agent, kind, ctx)
            if kind == "turn":  # v3p, living-1
                c2 = {**ctx, "prompt": prompt}
                q = re.search(r'\nWhy it is your turn: (\S+ \S+) said to you: "(.{4,})"\.\n', body)
                if q:
                    self._try("life/quote", C.life, agent, kind, body.replace(q.group(2), "Not " + q.group(2)[4:], 1), c2)
                why = re.search(r"\nWhy it is your turn: (.*)\n", body)
                sw = self._swap_name(why.group(1)) if why else None
                if sw:
                    self._try("life/who", C.life, agent, kind, body.replace(why.group(1), sw, 1), c2)
                mo = re.search(r"\nWhy it is your turn: (it is noon|it is dusk|you are hungry|your work is done), a moment", body)
                if mo:
                    other = next(x for x in LIFE_WHEN if x != mo.group(1) and LIFE_WHEN[x] not in LIFE_HOUR)
                    self._try("life/moment", C.life, agent, kind, body.replace(mo.group(1), other, 1), c2)
                tn = re.search(r"\nWhy it is your turn: (?:\S+ \S+ promised you|you owe \S+ \S+) (\d+) ", body)
                if tn:  # living-2
                    new = tn.group(0).replace(f" {tn.group(1)} ", f" {int(tn.group(1)) + 1} ")
                    self._try("life/tension_number", C.life, agent, kind, body.replace(tn.group(0), new, 1), c2)
                led = re.search(r"\n(\S+ \S+) owes you (\d+) ", body) or re.search(r"\nYou owe (\S+ \S+) (\d+) ", body)
                if led:
                    new = led.group(0).replace(f" {led.group(2)} ", f" {int(led.group(2)) + 1} ")
                    self._try("debt/ledger_number", C.life, agent, kind, body.replace(led.group(0), new, 1), c2)
                none = re.search(r"\nOpen promises between you and (\S+ \S+): none\.", body)
                if none:
                    new = f"\n{none.group(1)} owes you 1 food by noon today."
                    self._try("debt/ledger_none", C.life, agent, kind, body.replace(none.group(0), new, 1), c2)
            if kind == "answer" and FEEL_NOTHING in body:  # living-3: the tail without the gate's sentence
                self._try("feel/gate", C.feel_gate, agent, body.replace(" " + FEEL_NOTHING, "", 1), ctx)
            elif kind == "answer" and " You answer them now." in body and (C.log.living and C.log.living.get("feel")
                                                                        or C.log.talk_hands and plain_all()):
                self._try("feel/gate", C.feel_gate, agent, body.replace(" You answer them now.",
                                                                       " You answer them now. " + FEEL_NOTHING, 1), ctx)
            for fb in secs.get("# How I feel", []) if kind in ("turn", "dawn", "answer") else []:  # living-3
                c2 = {**ctx, "prompt": prompt}
                fl = fb.split("\n")
                tw = re.search(r"You have no reason yet to trust them or not\.|You don't trust them\.|You are not sure "
                               r"you can count on them\.|You trust them a little\.|You trust them\.", fl[0])
                if tw:
                    alt = "You trust them." if tw.group(0) != "You trust them." else "You don't trust them."
                    self._try("feel/trust", C.feel, agent, kind, fb.replace(tw.group(0), alt, 1), c2, secs)
                kw = re.search(r"You have (hardly talked with them|talked with them on (one day|\d+ days))\.", fl[0])
                if kw:
                    alt = "You have talked with them on 7 days." if "7 days" not in kw.group(0) else "You have hardly talked with them."
                    self._try("feel/known", C.feel, agent, kind, fb.replace(kw.group(0), alt, 1), c2, secs)
                ww = re.match(rf"^About {C.NM}: (?P<w>You dislike them\.|You are wary of them\.|You have no strong feeling "
                              r"about them\.|You like them\.|You are close to them\.)", fl[0])
                if ww:  # v4-5
                    alt = "You are close to them." if ww.group("w") != "You are close to them." else "You dislike them."
                    self._try("feel/warmth", C.feel, agent, kind, fb.replace(ww.group("w"), alt, 1), c2, secs)
                gw = next((x for x in fl if x.startswith("Why: ") and re.search(r" gave you (\d+) ", x)), None)
                if gw:  # v4-5: a gift's count
                    gm = re.search(r" gave you (\d+) ", gw)
                    self._try("feel/gift_detail", C.feel, agent, kind, fb.replace(
                        gw, gw.replace(gm.group(0), f" gave you {int(gm.group(1)) + 1} ", 1), 1), c2, secs)
                mw = fl[-1]
                self._try("feel/mood", C.feel, agent, kind, "\n".join(fl[:-1] + [
                    "You feel very good." if mw != "You feel very good." else "You feel low."]), c2, secs)
                wl = next((x for x in fl if x.startswith("Why: ")), None)
                if wl:
                    wm = re.search(r"\((today at (\d\d):(\d\d)|yesterday|on Day (\d+))\)", wl)
                    alt = (f"(today at {(int(wm.group(2)) + 1) % 24:02d}:{wm.group(3)})" if wm.group(2) else
                           "(today at 12:00)" if wm.group(1) == "yesterday" else f"(on Day {int(wm.group(4)) + 1})")
                    self._try("feel/when", C.feel, agent, kind, fb.replace(wl, wl.replace(wm.group(0), alt, 1), 1), c2, secs)
                    sw = self._swap_name(wl)
                    if sw:
                        self._try("feel/cause_who", C.feel, agent, kind, fb.replace(wl, sw, 1), c2, secs)
                    self._try("feel/cause_drop", C.feel, agent, kind, "\n".join(x for x in fl if x != wl), c2, secs)
            for wb in secs.get("# What I am waiting for", []) if kind in ("turn", "dawn") else []:
                self._try("life/waits", C.waiting, agent, wb + " and more", ctx)
            if kind == "turn" and C.log.living and C.log.living.get("triggers") == "wants":  # v4-7-wants
                self.wants_plants(body, agent, kind, {**ctx, "prompt": prompt})
                sh = re.search(r'"aim_on":"([^"]*)"', prompt)
                if sh and C.log.aim_on:  # aim_on: an offered side turned the other way, or naming someone else; its line
                    c2, opts = {**ctx, "prompt": prompt}, sh.group(1).split("|")
                    om = AIMON_SIDE.match(opts[0])
                    if om:
                        nm = om.group("mine") or om.group("theirs")
                        turned = f"what {nm} owes me" if om.group("mine") else f"what I owe {nm}"
                        if turned not in opts:
                            self._try("aimon/side", C.life, agent, kind, body, {**c2, "prompt": prompt.replace(
                                sh.group(0), sh.group(0).replace(opts[0], turned, 1), 1)})
                        other = next((x for x in C.log.names.values() if x != nm and x != C.log.names.get(agent)
                                      and not any(x in y for y in opts)  # aim_comes' build: as the plant says,
                                      and C.holds_nothing(agent, C.log.ids[x], ctx["idx"])), None)  # one it holds nothing with
                        if other is not None:
                            self._try("aimon/who", C.life, agent, kind, body, {**c2, "prompt": prompt.replace(
                                sh.group(0), sh.group(0).replace(opts[0], opts[0].replace(nm, other), 1), 1)})
                    aim_ln = next((x for x in AIMON_LINES.values() if x in prompt), AIMON_LINE)  # aim_comes: the line
                    self._try("aimon/line", C.life, agent, kind, body, {**c2, "prompt": prompt.replace("\n" + aim_ln, "", 1)})
                if sh and C.log.aim_comes:  # aim_comes: an offered promise to come turned the other way, or naming
                    c2, opts = {**ctx, "prompt": prompt}, sh.group(1).split("|")  # someone else; the goods line
                    aim_co = next((o for o in opts if AIMCOMES_SIDE.match(o)), None)
                    if aim_co is not None:
                        aim_cm = AIMCOMES_SIDE.match(aim_co)
                        nm = aim_cm.group("mine") or aim_cm.group("theirs")
                        turned = f"{nm}'s promise to come to me" if aim_cm.group("mine") else f"my promise to come to {nm}"
                        if turned not in opts:
                            self._try("aimcomes/side", C.life, agent, kind, body, {**c2, "prompt": prompt.replace(
                                sh.group(0), sh.group(0).replace(aim_co, turned, 1), 1)})
                        other = next((x for x in C.log.names.values() if x != nm and x != C.log.names.get(agent)
                                      and not any(x in y for y in opts)
                                      and C.holds_nothing(agent, C.log.ids[x], ctx["idx"])), None)
                        if other is not None:
                            self._try("aimcomes/who", C.life, agent, kind, body, {**c2, "prompt": prompt.replace(
                                sh.group(0), sh.group(0).replace(aim_co, aim_co.replace(nm, other), 1), 1)})
                        aim_ln = next((x for x in AIMON_LINES.values() if x in prompt), None)
                        if aim_ln is not None and aim_ln != AIMON_LINE:
                            self._try("aimcomes/goods_line", C.life, agent, kind, body, {**c2, "prompt": prompt.replace(
                                aim_ln, AIMON_LINE, 1)})
            for ab in secs.get("# What I mean to do", []) if kind in ("turn", "answer") else []:  # v4-7-wants
                al = ab.split("\n")
                self._try("aims/dropped", C.meaning, agent, kind, "\n".join(al[:-1]), ctx)
                self._try("aims/words", C.meaning, agent, kind, ab.replace(": ", ": not ", 1), ctx)
                wm = re.search(r"\(set (today at (\d\d):(\d\d)|yesterday|on Day (\d+))\)", ab)
                if wm:
                    alt = (f"(set today at {(int(wm.group(2)) + 1) % 24:02d}:{wm.group(3)})" if wm.group(2) else
                           "(set today at 12:00)" if wm.group(1) == "yesterday" else f"(set on Day {int(wm.group(4)) + 1})")
                    self._try("aims/when", C.meaning, agent, kind, ab.replace(wm.group(0), alt, 1), ctx)
                sw = self._swap_name(al[0])
                if sw:
                    self._try("aims/who", C.meaning, agent, kind, "\n".join([sw] + al[1:]), ctx)
                other = next(n for n in self.names if n not in ab)
                self._try("aims/added", C.meaning, agent, kind, ab + f"\n- {other}: visit them (set today at 08:00)", ctx)
                self._try("aims/missing", C.aims_presence, agent, kind, False, ctx)
            if kind in ("turn", "answer") and "# What I mean to do" not in secs and not (C.wanter(agent) and C.log.aims.get(agent)):
                self._try("aims/stray", C.aims_presence, agent, kind, True, ctx)
            oc = re.search(r" Why you stop to think: (?P<o>.+?)\.(?= [A-Z]|$)", body, re.S) if kind == "deliberate" else None
            if oc:  # v4-5: the occasion, one fact changed
                o = oc.group("o")
                ph = re.search(r", whom you (are fond of|like|can't stand|dislike|care about), is here$", o)
                if ph:
                    alt = {"are fond of": "dislike", "like": "can't stand", "can't stand": "like", "dislike": "are fond of",
                           "care about": "can't stand"}[ph.group(1)]
                    self._try("occasion/person_rel", C.occasion, agent, body.replace(
                        f", whom you {ph.group(1)}, is here", f", whom you {alt}, is here", 1), ctx)
                sw = self._swap_name(o)
                if sw:
                    self._try("occasion/who", C.occasion, agent, body.replace(o, sw, 1), ctx)
                if o in HUNGER_OCC:
                    alt = next(x for x in HUNGER_OCC if x != o)
                    self._try("occasion/hunger_coin", C.occasion, agent, body.replace(o, alt, 1), ctx)
                    cf = re.search(r"You carry 0 food", body)
                    if cf:
                        self._try("occasion/hunger_food", C.occasion, agent, body.replace(cf.group(0), "You carry 1 food", 1), ctx)
                ie = re.match(r"^you (did|had to give up on) what you set out to do: ", o)
                if ie:
                    at = oc.start("o") + ie.end()
                    self._try("occasion/intent_goal", C.occasion, agent, body[:at] + "never " + body[at:], ctx)
                    alt = "had to give up on" if ie.group(1) == "did" else "did"
                    self._try("occasion/intent_end", C.occasion, agent, body.replace(
                        f"you {ie.group(1)} what you set out to do", f"you {alt} what you set out to do", 1), ctx)
            m = re.match(r"^Day (\d+), (\d\d):(\d\d)\.", body)
            if m:
                hh = int(m.group(2))
                new = f"Day {m.group(1)}, {(hh + 1) % 24:02d}:{m.group(3)}." + body[m.end():]
                self._try("now/clock", C.check, f"{nowh}\n{new}", agent, kind, tick, idx)


def load_pre70(path, checkout):
    spec = importlib.util.spec_from_file_location("pre70", path)
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    P.load(checkout)
    return P


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", required=True)
    ap.add_argument("--pre70", default="/mnt/project-files/research/preplay-70/check.py")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6])
    ap.add_argument("--minds", nargs="+", default=["stub", "hears", "fake"])
    ap.add_argument("--arms", nargs="+", default=["fly", "block"])
    ap.add_argument("--days", type=int, default=4)
    ap.add_argument("--agents", type=int, default=100)
    ap.add_argument("--cover", action="store_true")
    ap.add_argument("--only-cover", action="store_true")
    ap.add_argument("--mutate", type=int, default=0, help="test the checker: change one fact in lines of every Nth prompt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stake", action="append", default=[], metavar="K=V",
                    help="v3: start every world with persist.start(..., K=V) (V read as JSON, else a string)")
    ap.add_argument("--shapes-out", help="v3: write this run's shapes (a baseline for --shapes-known)")
    ap.add_argument("--about", action="store_true",
                    help="v3d: the player's \"Tell X to come find me.\" lines become \"What have you heard about X?\", X "
                         "someone the listener holds a claim about (answer-about's case), where it holds one")
    ap.add_argument("--shapes-known", nargs="*", default=[], help="v3: baseline shape files; any other shape is unknown")
    a = ap.parse_args()
    stakes = {}
    for kv in a.stake:
        k, _, v = kv.partition("=")
        try:
            stakes[k] = json.loads(v)
        except ValueError:
            stakes[k] = v
    co = os.path.abspath(a.checkout)
    sys.path.insert(0, co)
    P = load_pre70(a.pre70, co)
    import asiimov
    assert asiimov.__file__.startswith(co + "/"), asiimov.__file__
    from asiimov import sim as S, sim_voice as V, sim_talk as T, memory as M, persist as PS
    try:  # quote-apart: the ends a quote may have with no sale
        from asiimov import verbs as VBQ
        QUOTE["ends"] = tuple(getattr(VBQ, "QUOTE_END", QUOTE["ends"]))
    except ImportError:
        pass
    if a.about:  # v3d: the player asks a villager about someone it has heard of
        from asiimov import invariants as INV
        istep0 = INV.Checker.step

        def about_step(self, acts):
            sim, out = CAP["sim"], []
            for x in acts:
                if sim is not None and x.get("kind") == "act" and x.get("action") == "say" \
                        and str(x.get("text", "")).startswith("Tell "):
                    ag, me = sim.state["agents"], (sim.state.get("player") or {}).get("agent")
                    lst = ag[x["target"]]
                    who = sorted({i for c in lst.get("claims", []) for i in c["about"]} - {me, lst["id"]})
                    if who:
                        pick = who[sim.state["tick"] % len(who)]
                        x = {**x, "text": f"What have you heard about {ag[pick]['name']}?"}
                        CAP["about"] += 1
                out.append(x)
            return istep0(self, out)
        INV.Checker.step = about_step
    try:  # v3d: count the answers whose shown claims answer-about changes (where the checkout has it)
        from asiimov import claims as CR
        has_aa = hasattr(CR, "ANSWER_ABOUT")
        from asiimov import contracts as CT
        OWN["on"] = hasattr(CT, "PROMISES_SHOWN")  # v3e: a build with own-promises' section
        try:  # v4-10: a player's line as a talk keeps it (Sim._said_to: _quotable(text, SAY_MAX)); breach-voids
            from asiimov import sim_base as SBM
            TALK["say_max"] = SBM.SAY_MAX
        except (ImportError, AttributeError):
            pass
        from asiimov import invariants as INVV
        VOIDS["on"] = hasattr(INVV, "_voids")
        SAYBACK["on"] = hasattr(CT, "SAYBACK_TURN")
        REFUSED["on"] = hasattr(CR, "refused_x")  # refgift: the checkout's claims carry a refused gift's outcome
        try:  # v3f: a build with record-lines' own acts (asiimov/own_acts.py) and its cap
            from asiimov import own_acts as OA
            OWN["acts"], OWN["cap"] = bool(OA.OWN_ACTS), OA.OWN_SHOWN
        except ImportError:
            pass
    except ImportError:
        has_aa = False
    if has_aa:
        told0 = S.Sim._told_lines

        def told(self, ag, kind, who=None, line=None, named=()):
            out = told0(self, ag, kind, who, line, named)
            if kind == "answer" and CAP["on"] and CR.ANSWER_ABOUT:
                CR.ANSWER_ABOUT = False
                try:
                    old = told0(self, ag, kind, who, line, named)
                finally:
                    CR.ANSWER_ABOUT = True
                CAP["aa_answers"] += 1
                CAP["aa_differ"] += old != out
            return out
        S.Sim._told_lines = told
    if stakes:  # v3: the PR's stake on, on top of play-70's flags
        start0 = PS.start

        def start(*x, **k):
            return start0(*x, **{**k, **stakes})
        PS.start = start
    os.makedirs(a.out, exist_ok=True)
    pre_dir = os.path.dirname(os.path.abspath(a.pre70))
    sys.path.insert(0, pre_dir)
    import fake_model
    CAP = {"sim": None, "on": True, "chk": None, "variant": None, "loans": 0, "about": 0, "aa_answers": 0, "aa_differ": 0,
           "asked": set(), "lens": []}  # v3f: each answer's prompt length in the engine's tokens (memory.tokens)
    tools = {"check.py": sha(os.path.abspath(__file__)), "preplay-70/check.py": sha(a.pre70),
             "preplay-70/fake_model.py": sha(os.path.join(pre_dir, "fake_model.py"))}

    init0 = S.Sim.__init__

    def init(self, *x, **k):
        init0(self, *x, **k)
        if CAP["on"] and CAP["sim"] is None:  # the world's own Sim (a replay's are left alone)
            CAP["sim"] = self
            price0 = (self.state.get("stall") or {}).get("price")
            CAP["chk"] = Checker(Log(self.events, self.events[0], price0))
            CAP["mut"] = Mutator(CAP["chk"].log, a.mutate) if a.mutate else None
            CAP["chk"].live = self  # v4-5: state the log doesn't carry, read at the prompt's tick
            if CAP["mut"] is not None:
                CAP["mut"].chk.live = self
            if CAP["variant"] == "cover":
                cover_player(self)
    S.Sim.__init__ = init

    def wrap(fn, name):
        def w(agent, *x, **k):
            r = fn(agent, *x, **k)
            sim = CAP["sim"]
            if CAP["on"] and sim is not None and agent is sim.state["agents"][agent["id"]]:
                kind = x[1] if name == "assemble_prompt" else "decide"
                if kind == "answer" and (agent["id"], sim.state["tick"]) not in CAP["asked"]:
                    # v3f: an answer's own prompt (the first assembled for it; text-1's and contract-2's copies follow)
                    CAP["asked"].add((agent["id"], sim.state["tick"]))
                    CAP["lens"].append(sum(r[1].values()))
                CAP["chk"].check(r[0], agent["id"], kind, sim.state["tick"], len(sim.events))
                if CAP.get("mut") is not None:
                    CAP["mut"].run(r[0], agent["id"], kind, sim.state["tick"], len(sim.events))
            return r
        return w
    for mod in (S, V):
        mod.assemble_prompt = wrap(M.assemble_prompt, "assemble_prompt")
    for mod in (S, T):
        mod.assemble_decide = wrap(M.assemble_decide, "assemble_decide")
    try:  # v3p, living-1: the two life calls' prompts, where the checkout has them
        from asiimov import sim_living as LV
        LV.life_prompt = wrap(LV.life_prompt, "assemble_prompt")
    except ImportError:
        pass
    try:  # v4-7, interpret (#242; two-way books from it, #244): its prompt, read as it is filed
        from asiimov import sim_interpret as SIN
        file0 = SIN.Interpret._interp_file

        def interp_file(self, speaker, listener, eid, line, attempt, agent):
            r = file0(self, speaker, listener, eid, line, attempt, agent)
            if CAP["on"] and self is CAP["sim"]:
                f = (self.state.get("interpreting") or {}).get(str(eid))
                idx, tick = len(self.events), self.state["tick"]
                if f is None:
                    CAP["chk"].bad("interp", "not_filed", str(eid), {"agent": listener["id"], "kind": "interpret",
                                                                    "tick": tick, "idx": idx})
                else:
                    prompt = json.loads(f["req"])["prompt"]
                    CAP["chk"].interp_check(prompt, speaker["id"], listener["id"], eid, tick, idx)
                    if CAP.get("mut") is not None:
                        CAP["mut"].interp_run(prompt, speaker["id"], listener["id"], eid, tick, idx)
                CAP["chk"].log.interp_said(speaker["id"], listener["id"], eid)
            return r
        SIN.Interpret._interp_file = interp_file
    except ImportError:
        pass
    rep0 = P.replay

    def rep(evs):
        CAP["on"] = False
        try:
            return rep0(evs)
        finally:
            CAP["on"] = True
    P.replay = rep

    # -- coverage worlds: minds that write core lines, and a player that pays every second loan late
    stub_reflect = P.StubMind._reflect
    reply0 = fake_model.reply_for

    def cover_reflect(self, v):
        out = stub_reflect(self, v)
        notes = [r for r in v["recent"] if r[:2].isdigit() and "woke up" not in r]
        pick = notes[-2:] if notes else []
        return {"core": (out["core"] + pick)[:2], "summary": out["summary"]}

    def cover_reply(name, schema, text):
        if name == "reflect":
            today = text.split("\n# Today\n", 1)[1].split("\n\n# ", 1)[0] if "\n# Today\n" in text else ""
            notes = [ln[2:] for ln in today.split("\n") if ln.startswith("- ") and "woke up" not in ln]
            h = int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)
            pick = [notes[(h + j) % len(notes)] for j in range(min(2, len(notes)))] if notes else []
            return {"core": list(dict.fromkeys(pick)), "summary": "a day"}
        return reply0(name, schema, text)

    def cover_player(sim):
        owed0 = sim._owed
        world_code = P.world.__code__
        late = {}  # contract id -> paid late (every second loan of the player's)

        def owed(by, to=None):
            out = owed0(by, to)
            if sys._getframe(1).f_code is not world_code:
                return out
            me = by
            keep = []
            for rec, i in out:
                if rec["id"] not in late:
                    CAP["loans"] += 1
                    late[rec["id"]] = CAP["loans"] % 2 == 0
                if not late[rec["id"]]:
                    keep.append((rec, i))
            if keep:
                return keep
            # past due and broken: seek and settle, which makes it good (mended)
            for cid in late:
                if not late[cid]:
                    continue
                for e in reversed(sim.events[-3000:]):
                    if e.kind == "breach" and e.data.get("contract") == cid and e.actor == me:
                        w = e.data["to"]
                        if sim._broken_to(sim.state["agents"][w], me) is not None:
                            return [({"id": cid, "clauses": [{"to": w}]}, 0)]
                        break
            return []
        sim._owed = owed

    worlds = []
    plan = []
    if not a.only_cover:
        plan += [(s, m, arm, "pre70") for s in a.seeds for m in a.minds for arm in a.arms]
    if a.cover or a.only_cover:
        plan += [(s, m, "fly", "cover") for s in a.seeds for m in ("stub", "fake")]
    built = S.FLOWN
    totals = collections.Counter()
    samples = collections.defaultdict(list)
    info = collections.Counter()
    cover = collections.Counter()
    whys = collections.defaultdict(collections.Counter)
    muts = collections.defaultdict(lambda: [0, 0])
    missed = collections.defaultdict(list)
    shapes = collections.Counter()
    shape_samples = {}
    out_jl = open(os.path.join(a.out, "worlds.jsonl"), "w")
    for s, m, arm, variant in plan:
        CAP.update(sim=None, chk=None, variant=variant, loans=0, about=0, aa_answers=0, aa_differ=0, asked=set(), lens=[])
        if variant == "cover":
            P.StubMind._reflect = cover_reflect
            fake_model.reply_for = cover_reply
        else:
            P.StubMind._reflect = stub_reflect
            fake_model.reply_for = reply0
        t0 = time.time()
        w = P.world(s, a.agents, a.days, m, built if arm == "fly" else ("plan", "reflect"))
        chk = CAP["chk"]
        res = chk.results()
        mut = CAP.get("mut")
        if mut is not None:
            mut.sayback_plants()  # v4-10, R4
            mut.quote_plants()  # quote-apart
            res["mutations"] = {k: [mut.caught[k], n] for k, n in sorted(mut.tried.items())}
            res["mutations_missed"] = dict(mut.missed)
        row = {"seed": s, "mind": m, "arm": arm, "variant": variant, "engine": S.ENGINE_VERSION,
               "ticks": w["ticks"], "events": w["events"], "replay": w["replay"],
               "invariant_breaches": w["invariant_breaches"], "errors": w["errors"],
               "goods_sent": w.get("goods_sent", {}),  # v3k: the goods acts the scripted player sent, by kind
               "after_now": w["times"].get("after_now", 0), "prompts_times": w["times"].get("prompts", 0),
               **{k: v for k, v in res.items() if k != "shapes"}, "stakes": stakes, "about_lines": CAP["about"],
               "answers_checked_aa": CAP["aa_answers"], "answers_aa_differ": CAP["aa_differ"],
               "answer_tokens": CAP["lens"], "wall_s": round(time.time() - t0, 1)}
        out_jl.write(json.dumps(row) + "\n")
        out_jl.flush()
        for cls, subs in res["by_class"].items():
            for sub, n in subs.items():
                totals[f"{cls}/{sub}"] += n
        for k, v in res["info"].items():
            info[k] += v
        for k, v in res["cover"].items():
            cover[k] += v
        for k, v in res["whys"].items():
            whys[k].update(v)
        for k, n in res["shapes"].items():
            shapes[k] += n
        for (wh, sh), smp in chk.shape_sample.items():
            shape_samples.setdefault(f"{wh}|{sh}", {**smp, "world": f"{s}-{m}-{arm}-{variant}"})
        for k, (c, n) in res.get("mutations", {}).items():
            muts[k][0] += c
            muts[k][1] += n
        for k, v in res.get("mutations_missed", {}).items():
            missed[k].extend(v[:max(0, 4 - len(missed[k]))])
        for (cls, sub), ss in chk.samples.items():
            if len(samples[f"{cls}/{sub}"]) < SAMPLES_PER:
                samples[f"{cls}/{sub}"].extend({**x, "key": None, "world": f"{s}-{m}-{arm}-{variant}"}
                                               for x in ss[:SAMPLES_PER - len(samples[f"{cls}/{sub}"])])
        for k, ss in chk.info_samples.items():
            if len(samples["info/" + k]) < SAMPLES_PER:
                samples["info/" + k].extend({**x, "world": f"{s}-{m}-{arm}-{variant}"} for x in ss[:3])
        bad = {k: v for k, v in totals.items() if not k.endswith("/lines")}
        print(json.dumps({"world": f"{s}-{m}-{arm}-{variant}", "wall_s": row["wall_s"], "replay": w["replay"],
                          "inv": w["invariant_breaches"],
                          "bad": {f"{c}/{x}": n for c, xs in res["by_class"].items() for x, n in xs.items() if x != "lines"}}),
              flush=True)
        worlds.append(row)
    if a.shapes_out:
        json.dump({"engine": S.ENGINE_VERSION, "stakes": stakes, "shapes": dict(sorted(shapes.items())),
                   "samples": {k: shape_samples[k] for k in sorted(shapes)}}, open(a.shapes_out, "w"), indent=0)
    if a.shapes_known:
        known = set()
        for f in a.shapes_known:
            known |= set(json.load(open(f))["shapes"])
        for k in sorted(shapes):
            if k not in known:
                wh = k.split("|", 1)[0]
                totals[f"unknown/{wh}"] += shapes[k]
                if len(samples[f"unknown/{wh}"]) < 60:
                    samples[f"unknown/{wh}"].append({"shape": k.split("|", 1)[1], "n": shapes[k], **shape_samples[k]})
    summary = {"engine": S.ENGINE_VERSION, "checkout": co, "days": a.days, "agents": a.agents, "worlds": len(worlds),
               "stakes": stakes, "shapes": len(shapes), "shapes_known": [sha(f) for f in a.shapes_known],
               "tools_sha256": tools, "totals": dict(totals), "info": dict(info), "cover": dict(sorted(cover.items())),
               "mutations": dict(sorted(muts.items())), "mutations_missed": dict(missed),
               "whys": {k: dict(v.most_common()) for k, v in whys.items()}}
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    json.dump(samples, open(os.path.join(a.out, "samples.json"), "w"), indent=1, default=str)
    print(json.dumps(summary["totals"]))


if __name__ == "__main__":
    main()
