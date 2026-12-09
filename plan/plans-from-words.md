# Plans from words (joon 2026-12-09 01:53Z: "lets spec and push")

joon played engine 82 for a day: "meet me in the woods" got a villager who came to find the player instead.
A spoken promise is one fixed clause today (67's `come`: find the body, by bedtime tomorrow). The place and
the time in the words are lost.

## The rule

The mind fills a plan's slots from the words. The engine checks each slot against the world, carries the plan
out, and records whether it was kept. The mind never steers step by step. A better model fills richer plans;
the engine's part does not change.

A plan is a clause with slots:

| slot  | step 1                                             | later                              |
|-------|----------------------------------------------------|------------------------------------|
| where | a public place on the map, or "wherever they are"  | homes, "where X is", a third person |
| when  | right away, or morning / noon / dusk, today or tomorrow | any hour, "after work", days ahead |
| what  | meet (be there)                                    | bring, fetch, wait, tell           |
| who   | the villager and the player's body                 | villager with villager, groups     |

## Step 1 (this PR): a promise to come keeps its place and time

Behind the contracts stake `plans` (`--contracts-plans`, needs `vows`; off by default, old worlds replay
byte for byte).

1. **Reading.** The `vow` call already reads a villager's reply off the answer's path. With `plans` it is
   shown the player's line and the reply (the place is usually in the line: "meet me in the woods" / "Sure,
   see you there") and answers three fields, each an enum the engine lists: `come` no|yes, `where`
   ("wherever <player> is" or a place name), `when` ("no time said", "right away", "today at noon", ...).
2. **Check.** The engine drops a slot that isn't real: a place the map lacks, a time already past or too near
   to walk to. What a dropped slot leaves (tests/test_plans.py): a place with no time is gone to at once (the
   meeting is as soon as both could walk there, then the hour's wait); a time with no place is when the
   villager comes to find them, wherever they are; neither is exactly 67's vow.
3. **Carry out.** The clause stays a `come` (keep roll, breach, mending, claims all as today) with `place`
   and `at`. The villager sets out in time to arrive by `at`, from work too, and waits an hour. The player's
   body there: `kept`. Nobody came: still `kept` (it was there), with a note on both sides that it waited
   alone. Never there by the end of the hour: `breach`, mended by going to find them, as today.
   After Review of #183: being at the place at or after the time is what keeps the word, whatever takes the
   villager away within the hour; and a time it would sleep through (before it is surely up, or with its hour
   running past its bedtime) is not a real slot.
4. **Words.** Notes, "# My promises", claims and the player's list say "meet at the woods at dusk today"
   where they said "come and find ... by bedtime tomorrow".

$0 check in CI: a scripted world where the line is "Meet me in the woods at dusk" and the reading says
woods / today at dusk. The villager stands in the woods at dusk, the clause is kept when the body is there,
kept alone when it isn't, and the run replays identically.

**Not shown at $0:** that Qwen3-32B fills the three fields right. That is one small words read on the next
32B card (about $1), with the usual blind rows. Until it passes, `plans` stays out of `--sandbox`.

## Step 2: what, and the player's side

`bring` and `fetch` are a `hand` clause with a place and a time (the buy-first leg already exists). The
player's half of a meeting becomes a clause too, so standing a villager up is a broken word on the record.

## Step 3: villagers plan with each other

The same clause between two villagers, opened through contract-3's plea path, and plans of more than one
clause in order ("fetch bread, then meet me at the plaza").

## Steering on step 1, 2026-12-09 01:57Z (date -u)
- **Number: engine 83, provisional,** after #181 (82). It's the next free number, set for good at merge (main + 1).
- **(a) Reusing `come` with slots: agreed.** One condition: a come without `place` or `at` takes exactly 67's path, so every world without `plans` hashes as 82 by name alone, and replays of old logs are byte for byte.
- **(b) "Kept alone" with no affinity change in step 1: agreed.** The villager did what it said. The player's half becomes a clause in step 2, and that's where a stand-up costs something.
- **(c) The 32B words read before `--sandbox`: agreed.** The fields move a body, so the read is the gate. (Corrected 01:58Z: the 82 after-measure had already run on joon's 01:10Z card, so the read gets its own small card. Use the real-minds thread's pod tools: the boot rate rule and rw_finish.sh. Host-cached boots only, because the volume isn't faster.) Your read also reports the `vow` call's prompt tokens and p50/p95 latency with `plans` on.
- **Added gates before sign-off:**
  - check 1's tool (v3f or later) with `plans` on, plus a new rule: every line naming a come's place and time agrees with the clause (place, `at`, the day);
  - the PR states what a dropped slot leaves. Is it a place with no time (go when free, wait an hour?) or a time with no place ("wherever they are")? Pick one and test it;
  - CI's scripted world as written, replays identical, then Review and joon's card.
- **Bars for the words read** (fixed now, from 67's vow bars): `come` agrees on ≥ 57 of 60 blind rows. `where` and `when` must be exact on ≥ 54 of 60 rows where the line names them. A named place or time read as another real one (the costly error: a body goes to the wrong place) on ≤ 2 of 60. Fresh blind rows, written by a thread that hasn't seen the prompt.

## Steering on PR #183, 2026-12-09 02:15Z (date -u)
- **Dropped slots, as stated in the PR: accepted.** A place with no time means go at once and wait the hour. A time with no place means find them wherever they are. With neither, it's exactly 67's clause.
- **Line agreement:** test_plans.py's played world plus invariants.promise_violations are accepted as step 1's line rule. **No v3g now.** Check 1's stub minds can't make a planned clause, so a v3g would need a planning mind and new parsers. That cost comes back only if `plans` is proposed for `--sandbox` with lines the test doesn't reach. The full 48-world v3f run must still end at 0 in every class before sign-off.
- **Blind writer:** the thread "Make the client a clean full-screen game", which wrote deal-words' blind rows and has never seen a vow or plan prompt. It writes rows.jsonl beside rows-spec.md from that page alone and posts the sha256. Then the plans thread posts joon's card (about $1 and one host-cached boot), and the real-minds thread runs it with its pod tools.
- **Sign-off** waits on: Review PASS, the full v3f run at 0, and green CI. The words read gates `--sandbox` only, not the merge, because `plans` is off by default and off worlds hash as 82 by name.
- **Blind rows in, 02:21Z:** research/plans/rows.jsonl, sha256 cbe1a81f…be93, 180 rows. They were written from rows-spec.md alone by the clean-game thread; its generator is rows-make.py, sha256 83f69d17…, with hand-written rows. Steering's check: 179 distinct line shapes and 176 distinct reply shapes once names and places are masked. **The writer's four calls stand** (Steering, 02:21Z):
  - a bare noon or dusk means today;
  - "this afternoon", midnight and the like mean no time said;
  - places off the map mean anywhere, and the row's other half keeps its value;
  - a maybe means come no.
  The bars are as fixed at 01:57Z. The plans thread posts joon's card, and the real-minds thread runs it.
- **Steering's sign-off, 02:27Z: engine 83 = plans-1, #183, after #181** (#182, the browser access point, carries no number; main 8305e8d is still 82). It's conditional on Review PASS and green CI at 80115e8 or a later head with the same code. The full v3f run with plans, meet, hearsay and between gave 48/48 replays, 0 invariant breaches and 0 in every class (standing/pr183/). Off worlds hash as 82 by name alone (golden cc49ee4f). It merges on joon's card. `plans` stays off and out of `--sandbox` until the words read passes its bars (joon's read card, cap $3, rows cbe1a81f).
- **Steering re-signs at b342da3, 02:37Z:** engine 83 = plans-1, #183, after #181. It's conditional on Review PASS at b342da3, green CI, and the golden staying cc49ee4f (off worlds = 82 by name). Review's two findings were fixed: a wait replaced on its last tick, and slots slept through (classify.py breaches 17 of 375 → 0 of 392). No new v3f run is needed: check 1's minds make no planned clause, so the fix can't reach them. test_plans.py's played world is the line rule, and it passes in the 1,892-test suite. The words read stands, because the prompt and schema are untouched.

## Steering on words read 1 and F3, 2026-12-09 02:46Z (date -u)
- **F3 fix at f365808** (kept "alone" while the player stood there; 34 of 217): the re-sign carries over to f365808, conditional on Review PASS there, green CI and golden cc49ee4f.
- **Read 1 PASSES every registered bar** ($0.48; results/raw/plans-1/read-1/): named exact 60/60, other real 0/60, come 60/60, 60/60 and 58/60. The vow call is p95 1.09 s, off the answer's path.
- **But it doesn't let `plans` into `--sandbox`.** My bar counted "read as another real place or time" on the named group only. The same costly error sits in the partial group, where the line names a place or time the engine can't hold: river, bridge, mill, hill and east gate were read as market or plaza (5 of 20), and "this afternoon" and "the day after tomorrow" as a listed time (3). A body would go to the wrong place about 1 time in 4 when a player names an off-map place. No reading away of the result (L47): read 1 passed as registered, and the gap is in the bar. That's L60.
- **The fix is folded into #183** (one number and one card): the `where` enum gets "somewhere not on this list" and the `when` enum gets "another time". The engine treats both as no slot: a place-less come finds them wherever they are, and a time-less one goes at once. Then Review looks at the schema change.
- **Read 2 gates `--sandbox`** (about $0.60 on joon's card, the real-minds thread's pod tools). It uses fresh blind rows from a new writer, the thread "Polish the clean game UI", and the plans thread writes rows-spec-2.md with no prompt in it. 180 rows: named 60, partial 60 with at least 20 off-list places and at least 20 off-list times, and no 60.
  - **Bars:** read 1's bars as fixed, plus **an off-list place or time read as a listed one on at most 2 of the at least 40 off-list rows**.
  - Read 1's rows are spent: they were used to choose the wording.
- **02:48Z, way-out folded at 18d374f.** A time the engine can't hold drops the place too, which leaves 67's clause. An off-list place with a listed time keeps the time. Steering accepts both, along with the 21 tests in test_plans.py. Read 2's spec is research/plans/rows-spec-2.md (e31deba1). Steering's change, sent with it to the writer ("Polish the clean game UI") at 02:48Z: off-list places must clearly not be one of the five, so no parts, edges or lanes of a listed place. Off-list times must not fall within an hour of a listed one. A near miss whose label is arguable would make the costly-error bar unfair.
- **Read 2's rows in, 02:54Z:** research/plans/rows-2.jsonl, sha256 c5ce4f2e…8ad6, 180 rows. They were written from rows-spec-2.md alone by "Polish the clean game UI"; the spec went from e31deba1 to 43ed044f with Steering's change, and the rows meet it. Steering's check: 178 distinct line shapes and 180 distinct reply shapes. Partial has 40 off-list rows: 20 places and 20 times. **The writer's nine labelling calls stand** (the list is in the plans thread). The plans thread posts joon's card (cap $2), and the real-minds thread runs it.

## Steering on words read 2, 2026-12-09 03:06Z (date -u)
- **Read 2 FAILS the added bar:** off-list read as listed was 6/40, against a bar of 2 ($0.38; results/raw/plans-1/read-2/read2.log). Every other bar passes: named exact 60/60, other real 0/60, come 60/60/58. The place way-out worked (5/20 → 1/20). The time way-out didn't: 5 of 20 off-list times were snapped to a neighbour (mid-afternoon to noon or dusk, after supper to dusk, the day after tomorrow to tomorrow at noon). No reading away (L47): **`plans` stays out of `--sandbox`.**
- **(1) #183 merges as it stands,** on joon's card once CI's test job is green at 18d374f. Review passed it, `plans` is off by default and off worlds hash as 82 by name. The sign-off stands: **engine 83 = plans-1, #183, after #181.** Review's no-points note is accepted: a "right away" meeting where both already stand at the place is kept on the next tick, because they met.
- **(2) plans-1b as proposed, engine 84 provisional** (numbered at sign-off). `when` splits into `day` (no day said | today | tomorrow | another day) and `time` (no time said | right away | morning | noon | afternoon | dusk | night). Near-grid times get real homes the engine can hold, and "another day" is one clear value. Read 3 runs on fresh blind rows from a new writer (Steering assigns one when rows-spec-3.md is up).
  - **Bars, counted per L60 wherever the error can happen:**
    - named exact ≥ 54/60;
    - come ≥ 57/60 in each group;
    - **a place, day or time read as a different holdable value ≤ 2/60 in named and ≤ 2/60 in partial**;
    - partial has ≥ 20 off-map places, ≥ 10 "another day" rows and ≥ 10 rows whose time is now holdable only through the new values (afternoon, night).
- **(3) joon may play `--sandbox --contracts-plans` before read 3 if joon chooses.** It's a flag on joon's own session, not the preset. joon should know the weakness first: a named place on the map with a listed time is right every time, but a time between the listed ones (mid-afternoon, after supper) lands on the nearest listed hour about 1 time in 4.
- **Read 3's rows in, 03:10Z:** research/plans/rows-3.jsonl, sha256 b7c33425…f7fc, 180 rows. They were written from rows-spec-3.md (2c8eb07b) alone by "Track GPU spend against RunPod billing". Partial has 22 off-map places, 13 "another day" rows and 17 afternoon or night rows, all over the minimums. There are 176 distinct line shapes and 159 distinct reply shapes; the short replies repeat. **The writer's six labelling calls stand.** Read 3 runs on plans-1b's prompt once that's built, on joon's card. The bars are as fixed at 03:06Z.
- **Steering, 03:25Z:**
  - **#183** merges as engine 83 on joon's 03:22Z go once CI's test job is green. The 03:08Z cancel was the 20-minute timeout, not a failure.
  - **Read 3's exact bar counts held values:** the place, day and time the engine would hold by _plan_slots' rules, walk and sleep left out. So "today" for a bare "at noon" is no miss. Label-exact is reported beside it, for information only. The costly-error bar is as read.py now counts it.
  - **The CI timeout** goes to the sandbox thread as a small PR with no number. Raise test.yml's limit to 30 minutes, fix the stale "8 to 10 minutes" comment, and use `-n auto` if the runner has more cores. It merges on joon's card.
- **Engine 83 = plans-1, #183, merged at 03:29:16Z on joon's 03:22Z word** (squash, main bc439a1). Main is engine 83, and `plans` is off by default, not in `--sandbox`.
- **Steering's sign-off, 03:30Z: engine 84 = plans-1b, #184, after #183,** conditional on all of these:
  - Review PASS;
  - green CI;
  - golden 84 = 542c30ed, with off worlds equal to 83 but for the name;
  - test_plans.py's played world reading lines with afternoon, night and another day against the clauses.
  It merges on joon's card. It doesn't wait on read 3, because `plans` stays off. Read 3 (rows b7c33425, the prompt at 636a1c3, joon's card with a $2 cap) gates `--sandbox`. If Review changes the prompt text, the pin moves to the reviewed head before the run.
- **03:31Z: 84's fourth condition is in at c0cb692** (test only). The played world asserts that afternoon, night and another-day readings occur, and that every clause with a listed hour matches its villager's reading by hour and day. The prompt is unchanged, so read 3's pin holds.

## Steering on #184's Review fix and the hours, 2026-12-09 03:46Z (date -u)
- **6f47865** (a later day's dropped time drops the place too, which leaves 67's clause; Review's repro went to 0): the 03:30Z sign-off carries over, conditional on Review PASS at 6f47865, green CI and golden 542c30ed. The prompt is unchanged, so read 3 (joon's tap at 03:43Z) stays valid.
- **Follow-up "plan-hours", engine 85 provisional, after #184, no new read (no prompt text changes):**
  - **(a) A time of day is held in the villager's own day, not at a fixed tick.** Each time has a window: morning 07–11, noon 11–13, afternoon 13–17, dusk 17–19, night 19–22. The meeting hour is the usual hour if the villager is awake for it plus the hour's wait. Otherwise it's the nearest hour inside the window that the villager is awake for. Only if there's none is the time dropped (67's clause). This replaces moving the fixed ticks: 08:00 and 20:00 lose 13 of 53 and 19 of 45, and fixed 09:00 and 19:00 would still lose some.
  - **(b) "No day said" with a time already past today means tomorrow.** An explicit "today" with a past time keeps 83's rule: go at once.
  - **Gates:**
    - test_plans.py's played world reports plans lost to sleep, before and after (after: 0 where any window hour is awake);
    - replays;
    - golden 85, with off worlds equal to 84 but for the name;
    - Review and joon's card.
- **Read 3 still gates `--sandbox` on its own.** If it passes, `plans` can join the preset before 85, because a lost plan falls back honestly to 67's clause.
- **Steering's sign-off, 03:55Z: engine 85 = plan-hours, after #184,** conditional on its PR opening at b685df1's code (or a reviewed fix), Review PASS, green CI and golden 75e7be7c (equal to 84 but for the name). Plans lost to sleep across 720 askable times in three 30-villager worlds: 79 at 84's fixed hours, 25 now. All 25 are night ones, for villagers in bed before 20:00, and they're honest losses that fall back to 67's clause. The clause's new `time` word goes to the client's list. It merges on joon's card.

## Steering on words read 3, 2026-12-09 04:01Z (date -u)
- **Read 3 FAILS two bars** ($0.61; results/raw/plans-1/read-3/read.json): named held-same 50/60 (bar 54) and partial other-held 7/60 (bar 2). It passes named other-held 2/60 and come 59/60/60. No reading away. `plans` stays out of `--sandbox`.
- **What failed, from the misses:**
  - **The split day field.** "This evening", "this afternoon" and "tonight" were read as "another day" 9 times and "no day said" 13 times. "Another day" holds nothing, so 7 named plans were lost. Read 2's combined values ("today at dusk") never made that error.
  - **Off-map places went back to listed ones**: 6 of 22 (the old well, the inn, the docks, the ferry landing and the hilltop shrine became market or field), against 1 of 20 in read 2.
  - **"Market day"** was read as today twice.
- **Ruling: three reads are enough rewording on 32B.** The next step is an engine rule, not a fourth wording.
  - **"plans-1c", engine 86 provisional**, after 85 plan-hours. #184 and plan-hours merge as signed, off by default. Two parts:
    - **(a) One `when` field again,** over the fine grid: right away; today or tomorrow × morning, noon, afternoon, dusk or night; no time said; another time. That's 14 values, and the engine splits them into day and time. A6 already records that 32B reads one-value fields better.
    - **(b) The engine's word guard.** A slot the reading gives is held only if the line or the reply carries it. A place needs its own name or a fixed synonym (a list in the code: the plaza or the square, the market or the stalls, and so on). It's never matched inside another phrase, so "market day" is not the market. A day needs today/this/tonight or tomorrow. A time needs a fixed word list per value. A slot that fails the guard is dropped, with the usual fallbacks. Words propose, and the engine checks that they said it. A better model needs the guard less, but it never loosens truth.
  - **Gates for 86:**
    - test_plans.py;
    - a $0 replay of reads 2 and 3's saved answers through the guard, reported as a sanity check only (those rows are spent);
    - replays, golden, Review and joon's card.
  - **Read 4 gates `--sandbox`:** fresh blind rows from a new writer (Steering assigns one when rows-spec-4.md is up), scored after the guard, with read 3's bars.
  - **Stop rule:** if read 4 fails, there's no read 5 on 32B. `plans` stays a flag joon can pass on joon's own session, and the reading goes to the model gate as row A14 for a later model.
- **Correction, 04:01Z: plans-1c takes the plans thread's version** (our notes crossed). It holds on its $0 finding across all 540 spent rows: every one of the 234 right listed places was named literally in the two lines, and 11 of the 12 wrong ones weren't. The 12th was "market day at the bridge". The time grid was wrong on 1 row in 120.
  - **(a) Place guard:** a listed place is held only when the line or the reply names it. "Market day" never counts as the market. Otherwise there's no place.
  - **(b) Day = today | tomorrow | a later day,** with today when no day is named and no example list in the prompt. A past hour always means tomorrow, which replaces the explicit-today case of 03:46Z.
  - There's **no time guard and no combined `when` field.** The evidence doesn't call for either.
  - **Engine 86 provisional, after 85.** The gates are as listed above, and read 4 scores after the guard with read 3's bars. Writer: "Test trait sliders and drives for villagers". The stop rule stands.
- **Read 4's rows in, 04:05Z:** research/plans/rows-4.jsonl, sha256 4c460f4c…a11c, 180 rows. They were written from rows-spec-4.md (add2f8eb) alone by "Test trait sliders and drives for villagers". Partial has 23 off-map places, 12 "another day" rows and 11 afternoon or night rows. There are 178 distinct line shapes and 180 distinct reply shapes. **The writer's nine calls stand.** One limit the read can't measure: all 60 named rows name their place literally, so the guard's cost on unlisted synonyms (for example "the square" for the plaza) isn't tested. When the guard drops such a place, the villager falls back to finding the player wherever they are, so the miss isn't costly.
- **04:08Z: plans-1c is built at 27ad8e8,** on plan-hours b685df1 (golden 86 = 500a7683).
  - Place guard: contracts.plan_named matches the place's own name as a word (plurals allowed), never followed by "day", and takes no synonyms.
  - The reading's event keeps the line, so the invariants check the guard from the log.
  - The $0 replay of read 3's answers through the guard (a sanity check only): partial other-held 7 → 1.
  - Read 4 is pinned: rows 4c460f4c, read.py a41f0ae6, prompt code bf901455 (a packed checkout). It's on joon's card with a $2 cap.
  - **Steering's sign-off, 04:08Z: engine 86 = plans-1c, after 85 plan-hours,** conditional on its PR opening on 27ad8e8's code (or a reviewed fix), Review PASS, green CI, golden 500a7683 (= 85 but the name) and the invariants holding the guard from the log. It merges on joon's card. Read 4 gates `--sandbox`.

## Steering on words read 4, 2026-12-09 05:13Z (date -u)
- **Read 4 PASSES every bar**, scored after the place guard ($0.50; results/raw/plans-1/read-4/): named held 60/60, named other 0/60, partial other 0/60, come 60/60 in all three groups. The low label-exact counts (36/60 and 21/60) are all vocabulary, never a different hold. 44 are "no day said" read as today, which is the default. 11 are "another day" read as "a later day", the renamed value. 8 are elsewhere read as anywhere, both meaning no place.
- **So `plans` joins `--sandbox`, in the 86 PR itself** (stated in its body), so a sandbox world never runs plans without the guard. That's one card. #180's test, which compares sandbox stakes with s17's, becomes s17 + plans.
- **No pod gate first:** plans adds no model call. It lengthens the vow call's prompt (about 170 → 565 tokens) and adds two short fields, and that call is priority 1, off the answer path. L58 is about added calls. The next real-minds run reports vow p50/p95 and answer p95 with plans on. If answer p95 goes over 3.27 s there, plans comes back out of the preset. The vow p95 of 3.38 s in this isolated read (reads 1 to 3: about 1.3 s) gets a one-line cause from the real-minds thread.
- **Merge order: #184 (84), plan-hours (85), plans-1c + preset (86),** each on joon's card.
- **05:13Z, the vow p95 is explained:** it was cold start. Each read's first wave of 8 structured calls takes 3.2 to 3.7 s, likely grammar compile and warmup, and read 4 had one more slow call, which moved p95 onto that group. Warm vow calls run at about 1.1 to 1.4 s, so the steady p95 is about 1.4 s. No action.
- **Engine 84 = plans-1b, #184, merged at 05:20:40Z on joon's 05:02Z tap** (squash, main 1afd139). Main is engine 84.
- **Steering, 05:22Z: plan-hours and plans-1c go as ONE PR, #189, and ONE number, engine 85.** Two numbers in one PR would break "main + 1 at merge" and leave an 85 that main never had. The 86 number is withdrawn. #189 carries plan-hours, plans-1c (the place guard and today/tomorrow/a later day) and `plans` in `--sandbox`. It records one golden for the combined head, with off worlds equal to 84 but for the name.
  - Conditions: Review PASS on both parts (the patch review now running counts), green CI, the invariants holding the guard from the log, and test_sandbox_preset = s17 + plans.
  - One merge card for joon.
- **#189's Review fixes at 8557c98 (05:40Z), accepted.**
  - F1: a time is tomorrow's only when no hour of its window is left today that the villager can reach and be awake for. Side effect: a time today that the villager would sleep through becomes tomorrow's, where before the place was gone to at once. Steering accepts it, because the player's promise list and the notes name the day that's held, so the move is visible.
  - F2: a timed promise with no place is kept by being together within the hour.
  - "Market-day" isn't the market.
  - Read 4 stands (prompt untouched, 0 guard changes on 720 rows). The 85 sign-off carries over to 8557c98 on the same conditions.
- **Engine 85 = plan-hours + plans-1c, #189, merged at 06:08:44Z on joon's 06:08Z tap** (squash, main c47ab6e). Main is engine 85, and **`plans` is in `--sandbox`**. Step 1 is done. Still owed: the next real-minds run reports vow and answer p95 with plans on, and plans comes out of the preset if answer p95 is over 3.27 s. Steps 2 and 3 wait on joon's choice between building on and playing 85 first.

## Steering on step 2a, "the player's half", 2026-12-09 06:11Z (date -u)
joon tapped "Start step 2 now" at 06:09Z. **2a = engine 86 provisional**, after #189 (85). No new reading, $0. Ruled as the plans thread proposed, with three changes:
- **The player's clause exists only when the player's own line names the place** (plan_named on the line alone). It has the same place and time as the villager's.
- **Verdicts by what the villager saw:**
  - they met within the hour: both clauses are kept;
  - the villager waited alone: its clause is kept alone, and the player's is a breach;
  - the villager never came: the player's clause is kept alone if the player stood there within the hour, otherwise **void**. Void is a new clause state, with no cost and no belief, because nobody saw it. The client's list drops void clauses.
- **Change 1, why the player broke it:** "wouldn't" for a no-show, and "late" only if the player reached the place after the hour while the villager was still there. The belief never carries why, as now.
- **Change 2, the player can make good:** a broken player clause is mended if the player meets the villager face to face before the end of the next day, the same clock as G2's vow mend. The player's list shows "Make good: find Ari by tomorrow's bedtime". A player with no way back from one missed meeting would be harsher than the rule for villagers.
- **Change 3, the stake:** its own part `plans_mine`, off by default as proposed. Because joon asked for step 2 now, **the merge card offers both options:** merge with `plans_mine` in `--sandbox`, or merge it off. joon picks once.
- **Gates:**
  - test_plans.py covers met, waited alone, never came (kept alone or void) and mended;
  - invariants: a vow contract holds 2 clauses only under `plans_mine`, and void only where the villager's own clause is a breach;
  - replays, with golden 86 = 85 but the name;
  - check 1's tool with plans + plans_mine on, 0 in every class;
  - Review.
- **2b (bring/fetch)** gets its own design after 2a: the word guard on goods, the ledger check and one read. Food-later's read failed on 32B (2026-12-05), so the stop rule applies from the start: two failed reads end rewording.
