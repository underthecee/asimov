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
