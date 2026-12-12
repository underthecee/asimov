# HANDOFF: asiimov engine, state as of 2026-12-12 08:45Z

For an agent that picks this up with no context. Owner: joon (GitHub `joonk7809`). joon has finals Dec 16 to 18
and other deadlines to Dec 20: batch questions, ask only for real decisions. Commits are cited by hash.
The branch-by-branch list is in [docs/handoff/BRANCHES.md](docs/handoff/BRANCHES.md).

## 1. Sixty seconds

- **What it is.** A deterministic, event-sourced, replayable village of LLM-minded villagers (`asiimov/`). A player
  inhabits one villager over a WebSocket (`python -m asiimov.live --sandbox`) through the Godot client
  (`client/godot`). Words propose and the engine's ledger moves state: promises, gifts, debts, sales, meetings.
- **main = `101d98c`** (2026-12-12 02:32:59Z) = engine **127** + #260 (`--living` defaults to `--living-triggers
  wants`; no engine number). Full suite: `python -m pytest -q -n 4` (about 3,000 tests, about 5 min on 4 cores).
- **Direction (joon, 2026-12-11).** Get one small world to feel right: `--sandbox --living`. Only two cores are
  being worked on:
  1. **Mind:** intentions and acts that come from wants, needs and impulses, with a persistent self.
  2. **Engine/ledger:** every act from words, dialogue or a villager's own turn books state correctly.

  Latency is parked as quality-of-life. Everything else (economy keys, client polish, model sweeps, research
  specs) is held until joon reopens it.
- **Work in flight.** Both core threads stopped at about 02:57Z on a usage limit, and joon paused the working
  threads at 08:32Z. Nothing is running. The merge queue is §4. Its unpushed work is now on `handoff/*` branches.

## 2. Where things live

| What | Where |
|---|---|
| Engine code, tests, CI | this repo, `underthecee/asimov` (main). AGENTS.md has the commands. |
| Evidence-layer repo sent to a peer's research swarm | `joonk7809/simuhc` (main `ff16ffc` on `0b313a3`, lock root `240aa555...`). Finished and sent. Leave it alone. |
| Plans, Steering rulings, run results, check-1 tools | Claude project files (`/mnt/project-files/` in Claude sessions), **not in this repo**: `plan/` (rulings: `plan/three-cores-steering.md`, read in order), `results/raw/...` (reads), `results/tools/` (sealed tools), `patches/`, `research/`. A copy of this doc is at `handoff/HANDOFF.md` there. |
| Check 1's standing gate (needed to merge core PRs) | the needed subset is copied here, verbatim and hash-checked: [docs/handoff/check1-kit/](docs/handoff/check1-kit/) (§6). |
| joon's own prompts and transcripts | `/Users/joon/Documents/ChatGPT/asiimov-working/exports/joon-prompts/` (local only; private: never commit it or send it outside). |
| Local git checkout on joon's Mac | `/Users/joon/Documents/ChatGPT/asiimov-working` (a clone of this repo). |
| Secrets (RunPod, OpenRouter) | the Claude cloud environment only. None are in the repo. Never print them. |

## 3. What's merged: engine numbers and keys

Numbers are automatic. The PR that merges takes main + 1. To re-pin when main moves under a PR: merge main, bump
`ENGINE_VERSION` in `asiimov/sim.py`, add the golden hash under the new name in `tests/test_world.py` (only the name
changes, for keyed-off work), bump `"engine"` in `client/godot/tests/fixtures/economy-1.json`, then get CI green.
Old logs refuse to replay across versions by design.

Recent numbers (the full history is in the `ENGINE_VERSION` comment block in `asiimov/sim.py`):

| # | PR | What | Key / flag | State |
|---|---|---|---|---|
| 127 | #257 | aim_comes: an intention about a come ends when the come is kept or broken | living row `aim_comes` (`--living-aim-on`) | off |
| 126 | #258 | vow-past: a question about a past visit isn't read as a vow | none | on |
| 125 | #255 | Part B: a villager's own give toward what it owes pays the debt | none | on |
| 124 | #254 | aim_on: a debt intention ends when its ledger side clears | `--living-aim-on` | off |
| 123 | #253 | remembered days named relative to now | `--memory-days` | off (paid run 2 FAILED it) |
| 122 | #251 | Phase 4 step 1: keep or break a promise from a cause | `--contracts-cause` | off (needs the clash arm, §5) |
| 121 | #249 | R3: promise slots only where the words carry them | none | on |
| 120 | #248 | mind-wants: own turns only from what the villager holds | `--living-triggers wants` | default with `--living` since #260 |
| 119 | #246 | vow gate | none | on |
| 118 | #244 | two-way step 1: the player's own promise is booked | `--twoway` (with `--interpret`) | off |
| — | #252 | Phase 4 reader (fields `plan/phase4-reading-fields.md`) | none | merged, no number |

**`--sandbox` preset** (`SANDBOX` in `asiimov/live.py`): things, hold, hold_free, hold_stride, typed, consent
private, relay, relay_voice, relay_come, relay_hearsay, contracts, contracts_propose, contracts_vows,
contracts_between, contracts_plans, contracts_plans_mine, meet_work, goods, goods_stall, goods_purse,
typed_answers, typed_hands, typed_buy. **Not in the preset (off):** `--living` and its rows, `--contracts-cause`,
`--memory-days`, `--twoway`, `--interpret`, the goods keys `work`, `wear`, `split`, `side`, `choose`.
Putting a key into `--sandbox` needs its registered read passed. If the read missed, it needs joon.

## 4. The merge queue, in order

Merging needs CI green (with replay), Review PASS on the head SHA, and check 1 at 0 on the PR's tree (§6). For
core PRs, joon's card of 2026-12-12 02:28Z ("Merge both as they pass") covers #259 and held body. joon's card of
2026-12-11 23:06Z covers symmetry, R4 and voids. Each merge gets one line in the project chat. The repo enforces
up-to-date branches (strict), so re-pin after every merge.

1. **#259 refused-gift memory** (ledger, takes **128**). Branch `claude/project-thread-xaceji`, head `aba4379`
   (= `01291c5` + main), tree `371e66ce`. The receiver of a typed gift that the engine refused learns what came of
   it. Unkeyed. Review PASS, CI green.
   - **Check 1:** 35/35 jobs exit 0, every class 0, 350/350 replays (run on `5731620`, tree `58748b44`, tool
     `19eccaf1`; it stands for aba4379). **Verdict NOT YET**: the self-test family `refused/claim_dropped` caught
     26/30 and 29/33. The 4 misses are agent 11's answer prompts at ticks 416, 428, 432 and 439.
   - **Next step:** the trace recipe in project file
     `results/raw/realness/c1-ledger/standing/refused-gift/at-5731620-on-aimcomes-v412aacr/CHECK1-pending.txt`.
     If the line is a true claim of another saying of the same words, the gate stands; merge. If not, fix the
     refgift rules first.
2. **#261 3a: each own act shows once, under its own day** (mind, takes **129** after #259). Branch
   `claude/project-thread-d6ug3v`, head `d1305d5` (Review F1 fixed). Memory row
   `today`, keyed off.
   - **Gate: not done.** The run on trial `a10691e` died at 2 of 37 jobs. The `today` and `days` sets on trial
     `dd9ec58` (tree `f19c05fc`, branch `handoff/trial-129-3a-f1`) finished at 02:58Z, but nobody has read them
     (`standing/today/at-dd9ec58-trial129f1-today/`). The all-eleven run on dd9ec58 was stopped at the pause and
     is partial. **Next step:** run all eleven sets on dd9ec58 (runner `37ee0ce9`, tool `f3afef7c`, about 1 h),
     summarize with `c1sum.py`, and have check 1 confirm. Review passed at `d1305d5` (08:33Z) and CI is green.
   - **Merge:** after #259 merges, re-pin #261 so its tree equals `f19c05fc`, or differs from it only in comments or
     tests. At merge, the standing tool becomes `f3afef7c` + runner `37ee0ce9`.
   - **Into `--sandbox`:** only after the 25-prompt re-ask passes (registered: `results/raw/mind/today-reask/`,
     b0d8d1b9; about $0.11, cap $0.30; it needs joon's spend card).
3. **Held body** (ledger, takes **130**). A come with an hour is kept by where its debtor's body stood, whoever
   holds it. A held debtor's meeting is seen. Three commits: `669f01d` (invariants only), `399890d` (engine +
   version 130), `ba47cef` (Review F1). Review PASS at F1, suite 2,984 there.
   - **To do:** run the twelve-set gate: `bash run-v412-switch-today-standing4.sh CHECKOUT OUT` (runner `c9ef9ea9`,
     tool `164d3137`). After #261 merges, restart from main, cherry-pick the three commits, and open the PR.
   - **Switch bar:** 0 invariant breaches. Every class is 0 except `note/no_cause`, `own/not_shown` and
     `own_act_missing/missing`, and each sample of those must be a released body's broken two-way line.
4. **Player symmetry** (131): `ab9c529`. The player's own give of a good its body owes pays that debt.
5. **R4, say it back**: `b23e11e`. A villager says back the promise a reading booked.
6. **Breach voids**: `b70a25a`. A breach names the player's half of the meeting it leaves void.
7. **Say-back** (two-way step 2, accepted 2026-12-11 23:45Z, design `plan/player-promises-sayback-option.md`):
   not built. Keyed off, built at $0 after R4, the way in is a typed yes via `answers`. It carries `own_acts`'
   two-way wording fix.

Items 3 to 6 existed only as bundles. They are now on `handoff/ledger-stack-131-on-a10691e` (as built). All of 1
to 6 are also on one line, **`handoff/core-queue` (`c1a0f20`; full suite 3,030 pass)**, for anyone who wants the
end state at once. Merge the pieces as separate PRs; don't merge core-queue itself.

## 5. Other open lines (next step, bar, evidence)

**Mind (core 1).** Bars: every own-turn act has a held cause; 0 intentions vanish; words and acts agree; check 6
reported on paid runs; a blind preference read before any mind default flips.
- **`cause` (122, off):** the planted worlds PASSED 36/36 at $0 (`results/raw/mind/cause-planted/`). Before the
  clash arm, Steering wants two $0 changes on `cause`'s key (2026-12-12 02:41Z):
  - (a) a promise let go by rule writes its actor a note naming the held cause;
  - (c) hunger counts only when the villager has no food and no coin for food at a reachable stall.

  Then the clash arm: a $0 fake-model dry run that counts clash-bearing decisions, then joon's card. The plan is one
  PR with two commits and one number. **The (c) work in progress is on `handoff/mind-cause-ac-wip` (`1ea7c47`, on
  dd9ec58).** `contracts._keep_cause` and `invariants.cause_violations` are done; `resolved` carries coin, price and
  stall. Tests are not updated yet: `test_cause.py`'s hungry case needs coin 0, and the PR needs new cases for
  rich-and-hungry (keeps its word), an empty stall (counts as hungry) and checker forgeries. (a) is not started.
  After both, build planted tool v2 (the hungry plant at coin 0, plus a rich-and-hungry twin that must keep) with
  a new registration, and re-read.
- **`acts`** (Phase 4 step 2, mind half; ledger readings decide asks and deals, never raw player text): the $0
  step-3 injection read PASSED (`results/raw/mind/step3-injection/read/READ.md`). The code is on
  `handoff/mind-acts-step2-wip` (`f94a135`, on main). Its check-1 builder is in `research/mind/` on that branch;
  rebase it onto the standing tool. It goes into `--sandbox` only after a paired paid arm.
- **Plan-step turns (b):** design accepted 2026-12-11 23:32Z (`research/mind/plan-steps/design.md`, ba2ca2e0). A
  living villager's planned person-step acts through a living turn. Keyed off, own paid arm.
- **A give names its count** (accepted, after `acts`): the patch is project file
  `patches/mind-count/count-on-94c4454.patch`. Its base is not on GitHub and it does **not** apply to main (version
  lines drifted). Rebuild it by hand, and count the failed-give words class in its arm.

**Ledger (core 2).** Bars: Neon's bars on fresh sealed rows; 0 false booked acts on labelled logs; check 1 at 0.
- The biggest open gap: narrow readers hold the typed request in only 47 of 115 pairs. Only a model reader closes
  it, and the model choice is joon's.
- A15 (typed player promises) is PARKED after promise read 2 failed. The code is on
  `handoff/a15-typed-promise-reading-parked`.

**Parked or held (don't start without joon).**
- Latency: bar if reopened, first reply word p50 ≤ 3 s, p95 ≤ 6 s, worst ≤ 12 s. Branches
  `claude/project-thread-3reoy1` and `handoff/latency-alive-1-stream-react`.
- Economy 5b: `handoff/economy-5b-till-wip`.
- Living-agent research: harness `claude/project-thread-ma680f`; latent state + `settle` act
  `claude/project-thread-r00eh0`; second brain `claude/project-thread-ft1v3u`.
- T3 client lane (`scripts/`, `client/godot/`, `docs/`) is owned outside this project. PR #233 is open and needs
  joon's card.
- #111 is a draft parked for v1.

## 6. Check 1 (the standing headless gate)

A sealed checker replays fake-minded worlds and reads every prompt line against the ledger. It is the gate for any
PR that writes prompt text or moves the ledger. Its copy here: `docs/handoff/check1-kit/` mirrors the project-file
paths. `KIT-SHA256SUMS` covers every file, and `results/tools/c1-ledger/SHA256SUMS` is the original seal list.

```
KIT=$PWD/docs/handoff/check1-kit
# The runners hardcode /mnt/project-files. Either symlink it (sudo ln -s $KIT /mnt/project-files) or use a rewritten copy:
sed "s#/mnt/project-files#$KIT#g" $KIT/results/raw/realness/c1-ledger/standing/v4/run-v412-aimcomes-standing4.sh > /tmp/run.sh
SETS=paid bash /tmp/run.sh /path/to/checkout /tmp/out     # about 2 min smoke; no SETS = all ten sets, ~45 min at 4 jobs
python3 -I $KIT/research/ledger-core/part-b/c1sum.py /tmp/out   # pass = every set's bad 0, inv 0, err 0, replays identical
```

The rewritten runner, with `SETS=paid` on main 101d98c, read inv 0, err 0, bad 0 in 10 of 10 worlds (checked
2026-12-12 08:45Z).

- **Standing now:** tool `d991e058` + runner `d47f084f`.
- **After #261:** `f3afef7c` + `37ee0ce9`.
- **For held body:** `164d3137` + `c9ef9ea9`.

Rules:
- Run from a clean checkout of the PR's tree, and record the tree hash.
- Keep runs in the foreground or with a long timeout. Background runs in Claude sessions die at 30 min.
- A keyed-off core change brings its check-1 rules first, plus a small standing set of its own.

## 7. Standing rules (joon's)

- **Needs joon's card:** paid spend (every run; at most one paid real-minds run a day), deletions (branches
  included), direction (opening or parking a line, which model serves play, putting a key into `--sandbox` after a
  missed read), and T3 client PRs.
- **Doesn't need joon:** merging engine PRs that pass CI + Review + check 1, and $0 builds.
- **Pods:** written preflight, a 3-minute stall watchdog, a hard cap, and kill when done. Every run appends to
  `results/spend-ledger.md`.
- **Design rules:**
  - Engine-enforced rules over prompt patches; build what improves as models improve.
  - Separate villagers by trait and drive variables, never by action words in a prompt.
  - Word guardrails (vow gate, R3, buy-words) are per-model gate rows, never widened by hand.
- **Evidence rules:**
  - A model reading that decides ledger state needs a registered blind read (fixed bars, sealed rows) before it
    goes on in `--sandbox`.
  - Seal a read's tool before the rows land, and read held-out seeds.
  - Cite commits by hash.
- **Working standard:** AGENTS.md. Lead with the result, verify before claiming, and do the smallest coherent change.

## 8. Known gaps in this handoff

- Claude project memory and the thread transcripts are not reachable from outside Claude. This doc distills them.
  The project-file `plan/` and `results/` hold the rulings and reads that are cited above.
- No unpushed code is known. The mind thread's `cause` (c) work in progress is on `handoff/mind-cause-ac-wip`.
- Deletion candidates (merged PR branches, closed PRs) are listed in BRANCHES.md. Nothing was deleted.
