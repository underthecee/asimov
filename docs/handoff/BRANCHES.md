# Branch inventory, underthecee/asimov (2026-12-12 ~08:45Z, main 101d98c)

Classes: IN-FLIGHT (open PR), PARKED, RESEARCH (no PR, results cite it), STALE (superseded, deletion candidate), MERGED (PR merged; branch is a deletion candidate). Nothing was deleted: deletions need joon.

## handoff/* branches (made by the handoff thread from project-file bundles/patches)

| Branch | Head | What |
|---|---|---|
| handoff/core-queue | c1a0f20 | The whole core merge queue on one line: #259 refused-gift + #261 3a with F1 (= dd9ec58) + held body (3 commits) + player symmetry + R4 + breach voids. Full suite 3,030 pass at c1a0f20. Version string says 131 (voids unnumbered). Trial only: merge the pieces as their own PRs. |
| handoff/trial-129-3a-f1 | dd9ec58 | Check-1 trial: #259 (aba4379) + #261 re-pinned as 129 + F1. Tree f19c05fc. Gate base for #261. |
| handoff/ledger-stack-131-on-a10691e | b70a25a | Ledger stack exactly as built (on a10691e, before F1): held-130-trial ba47cef (tree 080dccf1) + symmetry ab9c529 + R4 b23e11e + voids b70a25a. |
| handoff/mind-acts-step2-wip | f94a135 | Phase 4 step 2 mind half (`acts`, keyed off) applied to main 101d98c; 92 related tests pass. Not gated. |
| handoff/a15-typed-promise-reading-parked | c79144d | A15 typed-promise reading (living-4). PARKED: promise read 2 failed 23:31Z. |
| handoff/latency-alive-1-stream-react | 8910fa5 | Latency alive-1: read-ahead + streamed words + react (on b84fa5b). PARKED, conflicts with Steering 12:42Z rules. |
| handoff/mind-cause-ac-wip | 1ea7c47 | `cause` (c) WIP on dd9ec58: hunger is a cause only when the villager can't get food. Tests not updated. |
| handoff/economy-5b-till-wip | 0cbf2ce | Economy 5b `till` WIP on 600379b. HELD by Neon ruling. Untested. |

## Open PRs

| Branch | Head | Last commit | PR | Note |
|---|---|---|---|---|
| claude/project-thread-d6ug3v | d1305d5 | 2026-12-12 | OPEN #261 | IN-FLIGHT: PR #261 3a (mind). Owner: mind thread. |
| claude/project-thread-xaceji | aba4379 | 2026-12-12 | OPEN #259 | IN-FLIGHT: PR #259 refused-gift (ledger). Owner: ledger thread. |
| t3/intro-exposition-first-quest | 3bc431b | 2026-12-10 | OPEN #233 | IN-FLIGHT T3 lane: PR #233 client intro + first quest. Merge needs joon's card. |
| claude/project-thread-2q4hcv | b7e41ab | 2026-11-23 | OPEN #111 | PARKED for v1: PR #111 draft goods-1a. Do not merge. |

## Branches with no PR

| Branch | Head | Last commit | PR | Note |
|---|---|---|---|---|
| claude/project-thread-vrwecb | 101d98c | 2026-12-12 | NO-PR | This handoff PR. |
| claude/project-thread-3reoy1 | b84fa5b | 2026-12-11 | NO-PR | PARKED: latency alive-1 read-ahead (on cac6d79). Superset: handoff/latency-alive-1-stream-react. |
| claude/project-thread-r00eh0 | f38a4b6 | 2026-12-10 | NO-PR | RESEARCH (keep): latent-state tests + living key `settle` (not on main). See memory latent-live-tests. |
| claude/project-thread-ma680f | 1d62b7d | 2026-12-10 | NO-PR | RESEARCH (keep): living-agent harness + play.py (engine 95 base). Living-1..3 were ported to main as 101/102/105. |
| claude/project-thread-ft1v3u | 1b2dc65 | 2026-12-10 | NO-PR | RESEARCH (keep): second brain (Laya) read. Closed line. |
| claude/project-thread-ewydau | 02d4929 | 2026-12-08 | NO-PR | STALE research: deal-words candidate 2 (Dec 8). Superseded by typed acts/buy-words. |
| claude/project-thread-wavw9s | 9470159 | 2026-12-03 | NO-PR | OLD RESEARCH: past results cite these commits; keep unless joon says delete |
| claude/project-thread-pucdlf | 5bb41b5 | 2026-12-03 | NO-PR | OLD RESEARCH: past results cite these commits; keep unless joon says delete |
| claude/project-thread-7x50j6-talk1n | 9c1e6c8 | 2026-11-19 | NO-PR | OLD RESEARCH: past results cite these commits; keep unless joon says delete |
| claude/project-thread-7x50j6-scriptvoice | e2eeb24 | 2026-11-16 | NO-PR | OLD RESEARCH: past results cite these commits; keep unless joon says delete |
| claude/project-thread-kn12r6-dep | 039376c | 2026-11-14 | NO-PR | OLD RESEARCH: past results cite these commits; keep unless joon says delete |
| claude/project-thread-kn12r6-g3w | 9661ac1 | 2026-11-14 | NO-PR | OLD RESEARCH: past results cite these commits; keep unless joon says delete |
| claude/project-thread-kn12r6-neighbor | 9782763 | 2026-11-11 | NO-PR | OLD RESEARCH: past results cite these commits; keep unless joon says delete |
| claude/project-thread-kn12r6 | f0333f4 | 2026-11-09 | NO-PR | OLD RESEARCH: past results cite these commits; keep unless joon says delete |

## Closed (unmerged) PRs

| Branch | Head | Last commit | PR | Note |
|---|---|---|---|---|
| claude/relay-4-1796691296 | e2fbd00 | 2026-12-08 | closed #171 | STALE: closed #171; relay-4 merged later as engine 75 (#174). |
| claude/project-thread-gvdgcz | 85fefbc | 2026-11-08 | closed #34 | STALE, deletion candidate |
| claude/project-thread-52n88n | e9fedb4 | 2026-11-07 | closed #32 | STALE, deletion candidate |

## Merged PRs (deletion candidates)

| Branch | Head | Last commit | PR | Note |
|---|---|---|---|---|
| claude/project-thread-6f6x7i | 8b166be | 2026-12-11 | merged #236 (branch moved after) | MERGED, deletion candidate; branch has later commits, all already on main by content |
| claude/project-thread-96b2km | d43b4a1 | 2026-12-11 | merged #244 | MERGED, deletion candidate |
| claude/project-thread-vmdzd2 | b0f1e23 | 2026-12-11 | merged #245 | MERGED, deletion candidate |
| claude/project-thread-riddys | e60c09e | 2026-12-11 | merged #239 (branch moved after) | MERGED, deletion candidate; branch has later commits, all already on main by content |
| claude/project-thread-8hsh7o | bd1c866 | 2026-12-11 | merged #240 (branch moved after) | MERGED, deletion candidate; branch has later commits, all already on main by content |
| claude/project-thread-a4bf39 | 3259bc8 | 2026-12-11 | merged #234 | MERGED, deletion candidate |
| t3/p2-ledger-cues-opening-hook | d8ed37e | 2026-12-11 | merged #220 | MERGED, deletion candidate |
| claude/project-thread-pfjml7 | 195474c | 2026-12-10 | merged #217 | MERGED, deletion candidate |
| claude/project-thread-gpqnaq | b5f797b | 2026-12-10 | merged #238 | MERGED, deletion candidate |
| t3/work-real-ui-and-living-convo | 2037ee8 | 2026-12-10 | merged #232 | MERGED, deletion candidate |
| t3/playerexp-stride-words-clarity | d0cfcc0 | 2026-12-10 | merged #226 | MERGED, deletion candidate |
| claude/project-thread-ji59j5 | e8a67ce | 2026-12-10 | merged #206 | MERGED, deletion candidate |
| t3/free-body-words-only-switch | 4e14a58 | 2026-12-10 | merged #213 | MERGED, deletion candidate |
| t3/lane10a-visual-living-polish | aae3955 | 2026-12-10 | merged #211 | MERGED, deletion candidate |
| t3/lane8-walk-feel-pacing | c60e3f8 | 2026-12-10 | merged #207 | MERGED, deletion candidate |
| t3/lane9-living-thread-convo | 5040995 | 2026-12-10 | merged #209 | MERGED, deletion candidate |
| t3/lane8b-twilight-landing | c064141 | 2026-12-10 | merged #208 (branch moved after) | MERGED, deletion candidate; branch has later commits, all already on main by content |
| claude/project-thread-eby0o5 | b185c1c | 2026-12-10 | merged #200 | MERGED, deletion candidate |
| claude/project-thread-k325fj | 7d65462 | 2026-12-10 | merged #199 | MERGED, deletion candidate |
| t3/lane7-economy-and-feel | b18ea58 | 2026-12-10 | merged #205 | MERGED, deletion candidate |
| t3/lane6-feel-art-loading | fffc48e | 2026-12-09 | merged #198 | MERGED, deletion candidate |
| t3/lane5-economy-step1 | 12a6045 | 2026-12-09 | merged #196 | MERGED, deletion candidate |
| claude/project-thread-4pex4c | bc86531 | 2026-12-09 | merged #193 | MERGED, deletion candidate |
| claude/project-thread-n0nwdm | deebf64 | 2026-12-09 | merged #188 | MERGED, deletion candidate |
| claude/project-thread-2zkn9q | 26bc8c3 | 2026-12-09 | merged #187 | MERGED, deletion candidate |
| t3/lane4-game-feel-convo | bc59f49 | 2026-12-09 | merged #194 | MERGED, deletion candidate |
| t3/browser-access | 39c0fe8 | 2026-12-09 | merged #182 | MERGED, deletion candidate |
| t3/lane3-playtest-polish | 6fc0240 | 2026-12-09 | merged #190 | MERGED, deletion candidate |
| t3/lane2-stakes-onboarding | d82bf5d | 2026-12-08 | merged #186 | MERGED, deletion candidate |
| claude/project-thread-cxhtvb | 98d1890 | 2026-12-08 | merged #178 | MERGED, deletion candidate |
| claude/project-thread-icig2n | e41d479 | 2026-12-08 | merged #174 | MERGED, deletion candidate |
| claude/project-thread-hdmc2b | 3e94b5b | 2026-12-08 | merged #172 | MERGED, deletion candidate |
| claude/project-thread-xeg2bw | 307baaa | 2026-12-08 | merged #168 | MERGED, deletion candidate |
| claude/pod-data-center-179669074612426 | 596796c | 2026-12-07 | merged #169 | MERGED, deletion candidate |
| claude/project-thread-jzfbta | 4fc2323 | 2026-12-07 | merged #165 | MERGED, deletion candidate |
| claude/project-thread-mi9v58 | 8ab0352 | 2026-12-07 | merged #164 | MERGED, deletion candidate |
| claude/client-pick-coin-1796494058 | 79d8aa2 | 2026-12-05 | merged #156 | MERGED, deletion candidate |
| claude/project-thread-2zkn9q-guard | 207157b | 2026-12-05 | merged #153 | MERGED, deletion candidate |
| claude/asks-r-179647282311557 | 92cb139 | 2026-12-05 | merged #152 | MERGED, deletion candidate |
| claude/deliberate-fly-179647053612530 | 4f591ff | 2026-12-05 | merged #151 | MERGED, deletion candidate |
| claude/target-list-17964696874507 | 3885e42 | 2026-12-05 | merged #150 | MERGED, deletion candidate |
| claude/heard-1-179646695820164 | 4a148b4 | 2026-12-05 | merged #148 | MERGED, deletion candidate |
| claude/project-thread-2gbn72 | 7f501d1 | 2026-12-03 | merged #127 | MERGED, deletion candidate |
| claude/project-thread-7x50j6 | e3e8797 | 2026-12-02 | merged #124 | MERGED, deletion candidate |
| dori/agents-lints | 3c602ed | 2026-11-23 | merged #107 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-tcpfix | 5dff0fd | 2026-11-22 | merged #109 | MERGED, deletion candidate |
| claude/project-thread-bdf76c | 841d735 | 2026-11-21 | merged #108 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-tcpport | 67b2fe0 | 2026-11-20 | merged #105 | MERGED, deletion candidate |
| dori/ci-gate-guard | f31adfe | 2026-11-20 | merged #106 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-pace2 | d5e5f86 | 2026-11-20 | merged #104 | MERGED, deletion candidate |
| claude/project-thread-b7i1ce | b9a62f5 | 2026-11-20 | merged #103 | MERGED, deletion candidate |
| claude/project-thread-0z2m0p | 7a4ce5f | 2026-11-20 | merged #100 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-reportdeal | 880ecc9 | 2026-11-19 | merged #102 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-pace1 | a83df29 | 2026-11-19 | merged #99 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-polish | 9b97762 | 2026-11-19 | merged #98 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-talk1g | 9bc9478 | 2026-11-19 | merged #97 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-talk1 | 8651488 | 2026-11-19 | merged #96 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-repeats | c538714 | 2026-11-19 | merged #95 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-walkaway | 619d594 | 2026-11-18 | merged #93 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-answerfirst | 8c02ac7 | 2026-11-18 | merged #94 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-big | cc8180e | 2026-11-18 | merged #92 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-refused | 849c31a | 2026-11-18 | merged #91 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-talkbox | a44e7aa | 2026-11-18 | merged #90 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-warm | 002f278 | 2026-11-18 | merged #89 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-say3c | f75c1dd | 2026-11-18 | merged #88 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-podguard | c4ffc74 | 2026-11-18 | merged #86 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-e32 | 983a453 | 2026-11-18 | merged #87 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-say3b | c4bf4f0 | 2026-11-17 | merged #85 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-rpv2 | 799eff9 | 2026-11-17 | merged #84 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-e31 | ff167f1 | 2026-11-17 | merged #83 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-say3 | e806c94 | 2026-11-16 | merged #78 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-client-aipt1 | c04c6b3 | 2026-11-16 | merged #82 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-scriptvoice2 | 3614c58 | 2026-11-16 | merged #81 | MERGED, deletion candidate |
| claude/project-thread-eo851y | 46c38ff | 2026-11-16 | merged #80 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-narr2 | 0f55896 | 2026-11-16 | merged #79 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-pull2 | 822369c | 2026-11-16 | merged #77 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-vis | c707945 | 2026-11-16 | merged #76 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-say2 | 566457c | 2026-11-16 | merged #75 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-e29 | e943514 | 2026-11-16 | merged #74 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-say | 703985e | 2026-11-16 | merged #73 | MERGED, deletion candidate |
| claude/project-thread-kn12r6-supply | 5106360 | 2026-11-15 | merged #72 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-e2d | b64aec1 | 2026-11-14 | merged #71 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-e2c | 1800377 | 2026-11-14 | merged #70 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-e4 | 01d0040 | 2026-11-14 | merged #69 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-e2b | f8b2786 | 2026-11-14 | merged #68 | MERGED, deletion candidate |
| claude/project-thread-kn12r6-trade | 6bac8fd | 2026-11-14 | merged #67 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-feed | 465580c | 2026-11-14 | merged #64 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-plan | c388d68 | 2026-11-14 | merged #63 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-pull | 15116bd | 2026-11-14 | merged #65 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-narrate | 66263cd | 2026-11-14 | merged #61 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-c1 | f27f376 | 2026-11-14 | merged #60 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-goto | d575ddf | 2026-11-14 | merged #59 | MERGED, deletion candidate |
| claude/project-thread-kn12r6-neighbor2 | b0e904a | 2026-11-14 | merged #62 (branch moved after) | MERGED, deletion candidate; branch has later commits, all already on main by content |
| claude/project-thread-7x50j6-map | 3ffccdf | 2026-11-11 | merged #58 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-script | b3f8318 | 2026-11-11 | merged #57 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-pass | 8147689 | 2026-11-10 | merged #56 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-words | a874a04 | 2026-11-10 | merged #55 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-ask | 354cff3 | 2026-11-10 | merged #53 (branch moved after) | MERGED, deletion candidate; branch has later commits, all already on main by content |
| claude/project-thread-kn12r6-alms | 6d68137 | 2026-11-10 | merged #51 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-ux | cfa60cb | 2026-11-10 | merged #52 | MERGED, deletion candidate |
| claude/project-thread-oudc1n | f973d71 | 2026-11-10 | merged #50 | MERGED, deletion candidate |
| claude/project-thread-kn12r6-sick | 7dcec16 | 2026-11-09 | merged #49 | MERGED, deletion candidate |
| claude/project-thread-kn12r6-year | 4d09506 | 2026-11-09 | merged #48 | MERGED, deletion candidate |
| claude/project-thread-kn12r6-pay | 9a34c4d | 2026-11-09 | merged #47 | MERGED, deletion candidate |
| claude/project-thread-kn12r6-tithe | 7ea80c0 | 2026-11-09 | merged #46 | MERGED, deletion candidate |
| claude/project-thread-kbko88 | 33315b4 | 2026-11-09 | merged #45 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-live16 | c1770f4 | 2026-11-09 | merged #43 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-idle | a36a527 | 2026-11-09 | merged #42 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-client2 | a77d366 | 2026-11-09 | merged #41 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-inhab | d20b5f0 | 2026-11-09 | merged #40 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-pb1 | ed575b6 | 2026-11-09 | merged #39 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-pb | 7ac1fc3 | 2026-11-09 | merged #38 | MERGED, deletion candidate |
| claude/project-thread-7x50j6-godot | 22e404a | 2026-11-09 | merged #36 | MERGED, deletion candidate |
| claude/project-thread-aiopo0 | 5895a49 | 2026-11-08 | merged #33 | MERGED, deletion candidate |
| claude/project-thread-3xno2l | 05774d9 | 2026-11-07 | merged #29 | MERGED, deletion candidate |
| claude/project-thread-5wpr21 | a5ae6cf | 2026-11-07 | merged #26 | MERGED, deletion candidate |
| claude/project-thread-drmcc4 | 3f4f12f | 2026-11-07 | merged #24 | MERGED, deletion candidate |
| claude/project-thread-lgj10h | f775281 | 2026-11-07 | merged #23 | MERGED, deletion candidate |
| claude/project-thread-ln5btj | fe1c057 | 2026-11-06 | merged #22 | MERGED, deletion candidate |
| claude/project-thread-kt24bm | e0360b4 | 2026-11-05 | merged #17 | MERGED, deletion candidate |
| claude/project-thread-r99t5y | 6ba8daf | 2026-11-04 | merged #15 | MERGED, deletion candidate |
| claude/project-thread-2i2739 | c8f8a22 | 2026-11-04 | merged #11 | MERGED, deletion candidate |
| claude/project-thread-35yh61 | 1576e09 | 2026-11-04 | merged #9 | MERGED, deletion candidate |
| claude/project-thread-87ms3z | ecb858e | 2026-11-03 | merged #7 | MERGED, deletion candidate |
| claude/project-thread-t8nk6f | 2cc27e5 | 2026-11-03 | merged #5 | MERGED, deletion candidate |
| claude/project-thread-lkrj43 | b261d23 | 2026-11-03 | merged #3 | MERGED, deletion candidate |
| claude/project-thread-wy2xu2 | e380641 | 2026-11-03 | merged #4 | MERGED, deletion candidate |
| claude/project-thread-1nfd6b | ea088af | 2026-11-03 | merged #1 | MERGED, deletion candidate |
