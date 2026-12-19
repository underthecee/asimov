# Aorangi progression and refinement: the unified spec, with a 40-seed sizing read

Plan only, 2026-12-18. Wave B, Track D1. Written against `main` @ 20277f3 (Engine 155 plus client PR #292).

- This file is the only repo change.
- The sizing harness ran in `/tmp/aorangi-sizing-d1/` and was deleted before the commit; Appendix B says how to rebuild it.
- Nothing was spent: every run used StubMind at $0.
- **Corrected after merge** (Wave C, Track W1, against `main` @ 7eded59), from the Wave C D1–D3 report (`aorangi-wave-c/02-engine-157-blueprint.md`, "Wave C 02" below), itself $0:
  - the float finding: 40 and 60 *end* in the same state, but the float does bind (§0.2, §0.3, §4.5, §4.8);
  - measured real-mind costs and wall times (§1.4, §5.1, §6.1);
  - the 624-tick warm-up, and Fly's listen-first warm-up, now in `scripts/web_play.py` and `deploy/fly/entrypoint.sh` (§1.4, §5.1);
  - seven Engine 157 spec traps (§3, listed in §3.5);
  - wordings in §1.1–1.3, §2.6, §4.5, §4.10 and §6.2.

**What this does.** It merges the five Wave A reports into one roadmap and resolves every place they disagree (§2.6). It also answers what they left to a sizing read: a pre-registered $0 sweep of the Engine 157 economy and standing keys.

**Sources.** The Wave A reports are cited as 01–05 with their section numbers. They live outside the repo, in the Wave A scratch folder `aorangi-wave-a/`:
- 01 progression architecture;
- 02 refinement and agency audit;
- 03 client UX and progression UI;
- 04 economy, seasons and balance;
- 05 social minds and memory.

The three E154 blind reports are p1 (Oror Isrine, farmer), p2 (Rode Isvone, trader) and p3 (Anbalu Mika, woodcutter), labelled as the reports themselves and 02 and 05 label them. Code lines are at 20277f3.

**Map.**

| § | What |
|---|---|
| 0 | Summary: verdicts, Engine 157 defaults, decisions |
| 1 | Pacing reality, corrected |
| 2 | Cross-lane architecture map, and Wave A's contradictions resolved |
| 3 | Engine 157 spec for the three keys, and the rest of E157 |
| 4 | The 40-seed sizing read: method, every table, caveats, re-registration |
| 5 | Decisions for joon; settled engineering defaults |
| 6 | After E156: the blind playtest protocol, R1, and the metrics table |
| A, B | The pre-registration, verbatim; reproducing |

---

## 0. Summary

### 0.1 What the sizing read measured

**Scale.**
- 368 registered runs:
  - 40 seeds × 25 villagers × 7 days × 7 arms;
  - seed 31 at 14 and 24 days;
  - 10 seeds × 100 villagers × 7 days;
  - four 24-day soaks at 100 villagers.
- The same 368 runs again under the engine's own `invariants.Checker`.
- 150 post hoc runs, labelled as post hoc.

**Arms.**
- `civic`: the chest pays the watch, fills a granary from tonight's rot, and gives alms above a 60-coin float.
- `standing`: a heard kept word warms the hearer, vouched credit, and aid moves trust.
- `market2`: traders earn a 2-coin commission per meal instead of a wage.
- `combined`: all three together.

| Bar (01 §8, made exact in Appendix A) | civic | standing | market2 | combined | Registered verdict |
|---|---|---|---|---|---|
| **L** own ledgers, every tick, every run | 0 | 0 | 0 | 0 | **pass**: 0 violations in 368 runs, the soaks included. The engine's own Checker reads 0 on all 54 base runs. On the arms it reports their new terms, plus a replay-shadow chain the patches cause (§4.9) |
| **H** hunger at dawn, within ±2.0 pts of base on every seed | 2 seeds over (both *less* hunger) | pass | 1 seed over (less) | 4 seeds over (3 less, 1 more) | **fail at 25 villagers, pass at 100.** *(post hoc)* Two equally valid base worlds miss this bar on 3 of 40 seeds (§4.4), so at 25 it is below the noise floor |
| **G** granary full by Day 4 dawn on ≥ 80% of 25-villager seeds | 68% | – | – | 62% | **fail.** *(post hoc)* Lack of supply: 9 of 40 worlds offer under one day's rot in nights 1–4 |
| **A** alms affordable (chest − float ≥ 3) from Day 2 on ≥ 80% of seeds | 100% | (0%) | (0%) | 98% | **pass** for the civic arms; base is 0% at 25 villagers, as 01 found |
| **S** tier band at 25 and 100 villagers | pass / fail | fail / fail | pass / fail | fail / fail | **fail**: 01's cut-offs overshoot at 25 with the key on and are out of reach at 100 |
| **K** median villager holds ≥ 1 `kept:` belief on ≥ 80% of seeds | 0% | 92% | 0% | 88% | **pass** for both standing arms |
| Unpaid guard wages, 0 on every run (hard bar) | 0 | – | – | 0 | **pass**. At 100 villagers, Day 1's guard pay left as little as 4 coin of the 400 endowment |

### 0.2 What it locks: nothing, under its own rules

The lock rules were fixed before any arm ran (Appendix A). Applied as written, none of the three locks:

| Stake | Registered rule | Result | Why it failed |
|---|---|---|---|
| Alms float 60 | combined at 60 passes L, A and G with 0 unpaid; else 40 (G-only failure) or 100 (guard or A failure); else none | **none locks** | G fails at 60 and at 40 alike. *(post hoc)* The float binds on 2 of 40 worlds at 25 villagers (seeds 33 and 34, two nights each), yet 40 and 60 end in the same state on 40 of 40 seeds: those two differ on Days 2–3 and re-converge by Day 5 (§4.8). G fails on rot supply, not on the float |
| heard-kept 25, vouch 125%, aid once per pair per day | H and K pass and Respected+ ≤ 15% | **not locked** | H and K pass, but Respected+ is 18% at 25 villagers. The overshoot comes from the tier read's cut-offs, which 01 §4.4 left to this read to set (§4.6) |
| Commission 2 coin a meal | H passes on every seed, and pooled trader pay ≥ 80% of base | **not locked** | Trader pay is 76% of base over the 7-day window, and H misses on one seed, within noise. Over 24 days on seed 31 the commission reaches 96% of the wage, matching 04 |

### 0.3 Engine 157 defaults (recommended; provisional; keyed, off in `CORE_V2`)

Because nothing locked, these are recommendations, each with its reason. A key joins `CORE_V2` only after the E157 keyed read passes the corrected bars (§4.10) and joon approves.

| Key | Parameter | Default | Basis |
|---|---|---|---|
| `--civic` | `float` | **60** | Binds on 2 of 40 worlds at 25 villagers (9 of 10 at 100). 40 ends in the same state as 60 on 40 of 40 (7 of 10 at 100); on the 2 small worlds where it binds, only Days 2–3 differ (§4.8). 100 cost A on 2 of 10 seeds at 100 villagers |
| | `granary.days` | **1** (target = 1 × `_day_need()`) | Full by Day 5 dawn on every civic world with that much rot in nights 1–4 (31 of 31 at 25 villagers, 9 of 9 at 100) |
| | `granary.kin`, `granary.alms` | **1, 1** | Kin draws: 3.4 per 25-villager world a week, 14.1 at 100. Food alms never fired in the 100 civic and combined 7-day worlds. They are kept for the player's household and for empty-stall mornings, which the stub never produces |
| | `watch` | **1**: guards paid `min(chest, 6)` from the chest, with a shortfall receipt | 0 unpaid wage units in all 210 chest-paying runs |
| | `endow` | **max(400, 36 × guards)** (proposed; unmeasured) | At 100 villagers, Day 1's guard pay of 378–396 left 4–22 coin of a flat 400. 36 a guard is 27% above the heaviest Day-1 bill per guard measured at 100 villagers (28.3) |
| | `gift` | **1** (01's `give_chest`) | Player-only; no player in a $0 read, so unmeasured |
| `--standing` | `kept_heard` | **25** affinity, once per keeper per hearer | K passes: 92% of seeds |
| | `vouch_credit` | **125**% (caps 100 / 1000) | Fired 6.0 times per 25-villager world (pleas) |
| | `aid_need` | **600** hunger, or ill; trust `trust_step(+1)` once per (giver, receiver) per day | 8.5 aid moves per 25-villager world; the cap bit 0.1 times |
| `--market-commission` | `commission` | **2** coin per meal, no trader bench wage | Trader pay 76% of base over 7 days at 25 villagers, 96% over 24 days on seed 31. At 100 villagers it nearly doubles traders' own dawn hunger (2.10 → 4.00%, §4.7). **Gate: the LLM twin (04 §9) and the 100-villager hunger bar** |

### 0.4 Decisions for joon

The full table is §5.1. In short:
1. **Season reach.** How should a hosted visitor meet harvest and winter? Recommended: Day 1 stays for the E156 read, a harvest-day LLM-warmed template comes next, and resumable worlds come in Phase 2. Not TPS 0.25 as the default.
2. **Doing good counts.** Aid moves trust, `work_at for:` in E157, and a `work` clause for hiring in Phase 2.
3. **Standing is shown as signs and tallies.** No tier word, no numbers.
4. **The tithe buys the watch and the granary.** The balance is read at the plaza; your own stakes show everywhere.
5. **Traders on commission?** Lumpy, presence-driven pay with a thin tail at 100 villagers.
6. **How winter bites.** Gentle plus the household card now; hearth wood and winter sickness in Phase 2.
7. **The held body is the player's.** No auto-sell and no auto-stock; prompts instead.
8. **Good news travels, bad news stays louder.** 4:1.

---

## 1. Pacing reality, corrected

### 1.1 What the hosted world runs

| Fact | Where |
|---|---|
| 25 villagers, seed 31, `--core-v2`, per-visitor worlds | `deploy/fly/fly.toml:10-11, 24, 26` (`--core-v2` is `:11`) |
| Start tick 48 (Day 1 08:00) | `fly.toml:28` |
| **0.033 ticks a second** (30.3 s a tick) | `fly.toml:30` |
| Session cap 2,700 s | `fly.toml:20` |
| `google/gemma-4-31b-it`, v3 memory, answer hold | `fly.toml:17-18` |
| Local default: **1 tick a second** | `scripts/web_play.py:3288` |
| An inhabitant's act (any act except a walk or a hail) pulls the next tick forward, at least `PULL_MIN_S = 1.0` s after the last tick started | `asiimov/live.py:60, 230-237, 1063-1064` |
| A spoken exchange pulls two ticks: the `say` act pulls its tick, and the `said` (or `offered`) event that tick writes pulls the next one, in which the villager replies | `asiimov/live.py:1002-1007, 1085-1089` |
| A villager answers 40 spoken lines a day | `SPOKEN_CALLS`, `asiimov/sim.py:133` |
| 144 ticks a day of 10 minutes | `asiimov/sim_base.py:10` |
| Promises fall due at noon (72) and dusk (108) | `SLOTS`, `asiimov/contracts.py:71` |
| `yields [4,4,4,4,5,0,0]`: harvest is Day 5 (ticks 576–719), winter is Days 6–7 (720–1007) | `DEFAULT_STAKES["year"]`, `asiimov/sim.py:471` |

### 1.2 Two corrections to Wave A

1. **03 §0's timeline is local play, not hosted.** It reads "1 tick a second: tithe at 1.6 min, harvest at 8.8, winter at 11.2". That is `web_play.py`'s default.
   - On Fly an idle session reaches neither the first midnight (48.5 min) nor harvest (4.4 h) nor winter (5.7 h).
   - 04 §4.1 flagged this. It holds.
2. **01 §1.3's "a spoken line costs 40 minutes; about 20 lines a session" conflates two things.**
   - The 40 minutes is the E154 text harness, which advances 3 empty ticks after every `say` (02 F14). E155's "spoken cap 40" is the per-villager answer cap above.
   - In the engine a `say` pulls its own tick (`asiimov/live.py:1002-1007`), and the `said` it writes there pulls the reply's tick (`asiimov/live.py:1085-1089`).
   - So in hosted play a spoken exchange costs **two pulled ticks** (20 village minutes) plus the answer's model latency—still half of the 40-minute text-harness figure (which adds 3 empty ticks after `say`). A call's wall time is capped at 60 s (`LIVE_CALL_S`, `live.py:64`); the slowest successful call in the 62 and 67 playtests took 6.2 s.
   - The number of lines in a session is set by the player's pace and the 40-a-day cap per villager. It is not 20.

### 1.3 The Day-1 session in five chapters: exact math

These are 01 §7.1's chapters, anchored to clock ticks. Idle pace is the floor. Every act except a walk or a hail pulls the next tick forward (`asiimov/live.py:230-237`).

| Chapter | Clock (ticks) | Ticks | Real time at 0.033 tps (idle) | At 0.25 tps (idle) | One non-spoken act every 15 s (example) |
|---|---|---|---|---|---|
| 1. Morning | 08:00–11:50 (48–71) | 24 | 0:00–12:07 | 0:00–1:36 | 0:00–6:00 |
| 2. Noon reckoning | 12:00–13:00 (72–78) | 7 | 12:07–15:39 | 1:36–2:04 | 6:00–7:45 |
| 3. Afternoon | 13:10–17:50 (79–107) | 29 | 15:39–30:18 | 2:04–4:00 | 7:45–15:00 |
| 4. Dusk reckoning | 18:00–19:00 (108–114) | 7 | 30:18–33:50 | 4:00–4:28 | 15:00–16:45 |
| 5. Evening | 19:10–22:50 (115–137) | 23 | 33:50–45:00 (cap) | 4:28–6:00 | 16:45–22:30 |
| First tithe, at midnight (rot and the chest's spend run at 23:50, tick 143) | 24:00 (144) | | 48:29, after the cap | 6:24 | 24:00 |
| Reach at the 45-minute cap | | **89 ticks** (to tick 137) | | 675 ticks (to 723) | about 180 ticks (to about 228, Day 2 14:00) |

**Formula.** A tick lasts `min(1 / tps, the player's act interval + answer latency)` and never less than 1 s. Reach is `48 + 2700 / tick length`.

**Spoken lines pull two ticks.** The last column is for acts that pull one tick. A spoken line pulls two: the `say` pulls its tick, and the `said` it writes pulls the reply's (§1.1). So at one spoken line every 15 s the clock runs 2 ticks per 15 s. Noon comes at about 3:00, and the cap at about 360 ticks (to about tick 408, Day 3 20:00). The second pull does not wait for an answer: `_say` writes the `said` whether or not the villager has any of its 40 answers a day left (`asiimov/sim_talk.py:1096-1120`), so that cap limits the replies, not the clock.

**What E154 shows.** Its text-harness sessions reached ticks 116–220 (04 §4.1), spans of 68–172 ticks from tick 48. But that harness adds 3 empty ticks per `say` (02 F14), so a web-client player reaches less.

**Design consequences.**
- **Chapters hang on clock events**, the noon and dusk slots, which hold at any pace. They do not hang on line counts.
- **Talk speeds the clock.** A player acting every 15 s meets the noon reckoning in about 6 minutes, one speaking a line every 15 s in about 3, and an idle one in 12.
- **The dawn card fires only for players who pull past midnight.** Its restraint rules (03 §2.5, written for 2.4-minute days at 1 tps) stay right for local play. Hosted, the card is a rare event.

### 1.4 Bringing the season into a hosted session: three options

**A. TPS 0.25** (config only; 04 D2).
- **Clock.** 4 s a tick. An idle 45 minutes runs ticks 48–723, ending Day 6 at 00:30.
- **Milestones.**
  - First tithe at 6:24.
  - Harvest day begins at 35:12; its 08:00 is at 38:24.
  - **Winter begins at 44:48**, 12 s before the cap.
  - A village day lasts 9:36, and a chapter 28 s to 1:56.
- **Cost.** 675 ticks a session against 89, so about **7.6×** the mind turns per idle session. Whether `gemma-4-31b-it` can serve 25 villagers at 4 s a tick is unmeasured; a tick waits for its calls. In the logs Wave C 02 read, an LLM day tick takes 0.76–2.02 s on average (p95 up to 4.83 s), so 4 s holds on average but not at the tail.
- **What a visitor lives.** Five tithes (ticks 144–720), the granary filling, the harvest rush and the first winter midnight, but as a montage rather than a day.

**B. A harvest-day template, warmed by the LLM** (01 D1).
- **Warming.** `deploy/fly/entrypoint.sh:53-62` passes `--per-visitor ... --start-tick "$START_TICK"`, and `warm_template` (`scripts/web_play.py:3177-3196`, keyed by start tick at `:3157-3161`) warms the shared template once from tick 0 to tick 624 (Day 5 08:00) over the socket via `Launcher.warm()` (`:2946-3015`; Fly runs `--mind llm`, so `native=False` at `:3205` — `live.py:1556-1558` is not the Fly warm-up path). `Visitors.spawn` starts every visitor's copy with `start_tick=0` (`:861-863`), so warming is paid **once per template (per `ENGINE_VERSION`)**, never per visitor.
- **The session.** At 0.033 it runs ticks 624–713, Day 5 08:00–22:50. The visitor lives:
  - the harvest yield of 5;
  - the winter-stocking rush, `_stock_for_winter` (`asiimov/sim_economy.py:927`), which skips only the held body;
  - the chest past its 400 reserve and burning the excess each night (seed 31: 610 at that dawn), or, under `--civic`, the granary full;
  - four days of inherited claims, debts and trust.
- **Winter.** It begins at tick 720, 3:29 past the cap at idle pace. A player who pulls 7 ticks ahead of the idle pace reaches it.
- **Real operational constraints and traps.** (04 §4.1 warns that `ASIIMOV_START_TICK=624` runs the LLM warm-up of 624 ticks (576 past today's tick-48 template) *per visitor*. That does not apply on Fly, because `entrypoint.sh` warms the shared template once.)
  1. **One deadline covers the whole warm-up.** `--warm-wait` defaults to 600 s (`scripts/web_play.py:3294, 2953`), and an LLM warm-up of 624 ticks (576 past today's tick-48 template) takes 8–15 minutes.
     - *Fixed in Wave C W1:* `entrypoint.sh` now passes `--warm-wait "${ASIIMOV_WARM_WAIT:-600}"`, so the deploy raises it in `fly.toml [env]` with no code change (Wave C 02 suggests `ASIIMOV_WARM_WAIT = "2400"`, about 2.5× the slow estimate).
     - A timeout still exits 3 and Fly restarts the machine. The template persists on `/data`, so the reopened template carries on from its last tick and no progress is lost.
  2. **Listening came after the warm-up** (`scripts/web_play.py:3525-3556`), so Fly's `/healthz` check (`deploy/fly/fly.toml:40-45`, 240 s grace) failed any warm-up longer than the grace.
     - *Fixed in Wave C W1:* the per-visitor gateway now listens first (`_run_visitors`).
     - While the template warms, `/healthz` answers 200 and every other request answers 503 with `Retry-After: 5`. `/` and `/play/` get a page reading "Warming village: tick t of 624" that reloads itself; `/api/status`, `/ws` and the rest get that line as plain text.
     - A warm-up that fails stops the gateway with its exit code, so no visitor is served a half-warmed world. Keep the 240 s grace.
  3. `StaleTemplate` (`scripts/web_play.py:3164-3165, 3239-3241`) re-warms on every `ENGINE_VERSION` bump — so "once per template" really means once per engine version (E156 and E157 each re-warm).
  4. A StubMind warm-up costs $0, but the inherited four days would be stub-authored (AGENTS.md; 01 B′, 04 §6.7). Nor can the LLM finish a stub-warmed template: `persist.resume` refuses a different mind (`asiimov/persist.py:227-229`).
  5. **Autostop mid-warm.** Health checks are not proxied traffic, so with `min_machines_running = 0` (`fly.toml:38`) Fly's proxy may stop the only machine while it warms.
     - Progress is kept, and the next visitor's request restarts the warm-up where it stopped.
     - This is Wave C 02's reading of Fly's documented autostop rules, not something observed on Fly.
     - **Deploy procedure.** Hold `min_machines_running = 1` (or `auto_stop_machines = "off"`) for the deploy that introduces t624 and for each engine bump. Revert once `fly logs` shows `template template-s31-a25-t624-llm-core-v2: at tick 624`.
- **Cost (measured at $0, Wave C 02 §3).** About **$0.26–0.32 and 8–15 minutes** per warm-up, with a ceiling of $0.45 at list prices.
  - That is 890–1,130 calls and 1.22–1.53M engine-estimated prompt tokens.
  - It covers **624 LLM ticks from genesis**: the start tick is in the template's key (`scripts/web_play.py:3157-3161`), so t624 is a new template and re-pays the first 48 ticks too (+8% of ticks, about +2% of cost).
  - It is paid once per template and `ENGINE_VERSION`.
  - A visitor's harvest-day session (≤ 89 ticks) then costs about $0.054–0.068 (≤ $0.10 at list).
  - **The rate.** E154's recorded OpenRouter spend, $0.1417 for 570 calls, is **$0.209 per million engine-estimated prompt tokens**, output included. List prices put the ceiling at about $0.29/M.

**C. Resumable worlds plus a night fast-forward** (01 D8, §7.3).
- **Mechanism.**
  - Key each visitor's world by the gateway's anonymous `aw_sid` (`web_play.py:146-147`) instead of a fresh copy, and continue it with `--resume`.
  - `tests/test_persist.py` already guarantees a resumed run writes the same bytes.
  - When the held body sleeps, step fast to 06:00 or a wake. Pace never changes the log.
- **Math.** A visit is at most 89 idle ticks, one day's daytime, and a skipped night is about 48 ticks (22:00–06:00). A visitor lives **one village day per 45-minute visit**: harvest on the 5th visit, winter on the 6th.
- **Storage.** About 3 KB a tick (01 §7.3), about 3 MB a year.
- **The night fast-forward (measured at $0, Wave C 02 §3).** Night ticks make 0.31–0.56 mind calls each, so a 25-villager world-night (48 ticks) makes 15–27 calls, mostly reflect and plan. A skipped night costs about **$0.003–0.006** (≤ $0.008 at list) and takes **15–27 s**. At 100 villagers, multiply by 4.

**Recommendation (decision PD1, §5.1).**
1. **Keep Day 1 at 0.033 for the E156 blind read**, so it compares with E154.
2. **Then run B as a second hosted arm.** It is the cheapest way for a 45-minute visitor to meet the chest, the granary, the harvest rush and their household's winter stake, and it keeps the chapter pacing intact.
3. **Build C in Phase 2.** It is the real season.
4. **Do not make A the default.** It multiplies every visitor's per-minute cost by about 7.6 and turns a day into a 10-minute montage. If B is declined, run A once as a probe of serving capacity.

---

## 2. Cross-lane architecture map

### 2.1 Lanes in flight

| Lane | Branch | Contents (Wave A source) | Log and golden | Gate |
|---|---|---|---|---|
| **E156** (Track E1) | `t3/engine-156-refinement-social-memory` | **P0 agency and honesty** (02 §4): P0-1 honest unheld replies (lexical acceptance guard, `held: "unheld"` always); P0-2 every handover settles (`_give` mirrors `_offer_gift`); P0-3 narration guard, and question gifts wait for yes; P0-4 silence lapses, no refusal claim, no supply asks to a resting player; P0-5 work where you stand. **Social memory truth** (05 §5.1): F1 deed weights in `_note`; F3a aim "since then"; F4 "between you" line; F5 `Makers:` line; F6 heard-again provenance. **View-only reads** (no log change): static `welcome.world.year` and `welcome.world.tithe` (03 §3.2); personal everywhere-visible `view.tithe` (forecast, P0-6), `view.household`, and `view.standing` signs (01 §8 1a); and plaza-only `view.chest` (chest balance plus last night's tithe/granary reading; `notice_board.gd` accepts `view.chest` or `view.civic`). Every new per-tick `view` key needs a `VIEW_KEYS` entry (`asiimov/inhabitant.py:17`) plus spec lines in `plan/player-body-spec.md:152` and `plan/client-protocol.md` | `ENGINE_VERSION` 156; golden bump (the P0 rules and prompt lines change the log; the view reads must not, proved by the golden) | R0 ($0), then the E156 blind read (§6) |
| **Mind v3 F2** (Track M1) | `t3/mind-v3-sales-ledger-dedupe` | 05 F2: `_receipt` parses sales and purchases; `_balance` keeps one owe-nothing snapshot per person; drop recall hits whose text is already in the prompt (77% of recall lines duplicate the engine prompt, 05 §0); salt off in prod; new `--v3-no-stance` | None. Mind side; outputs are recorded, so replay never calls v3 | R1 (§6.3) picks the prod flags |
| **Client PR A** (Track C1) | `t3/client-p0-polish-first-10-min` | 03 §1: P0-1 the swallowed first click; P0-2 the intro reopening over the recap; P0-3 invisible stall completions; P0-4 the controller probe and one sound a beat; §1.5 #1–4, #7, #9 | Client only | One blind AI playtest of the web client at 1024 and 1600 px (03 §0, `scripts/aiplay.py`) before PR C |
| **Progression modules** (Track C2) | `t3/client-progression-ui-modules` | 03 §3.1's new modules: `almanac.gd`, `dawn_card.gd`, `notice_board.gd`, plus the chronicle core. Assumed to land as pure static cores with headless tests (03 §3.1's pattern), which render nothing when their protocol fields are absent ("no fallback guesses", 03 §2.1) | Client only | Fixture tests against engine-written fixtures (03 §2.1 `make_almanac_fixture.py`) |

### 2.2 Engine 157 (the next wave, sized here)

| Item | Source | What changes | Seam or key |
|---|---|---|---|
| `--civic` | 01 §5.3–5.4, 04 §6.2 | Granary (`store_in` and `store_out`), alms float, the watch paid by the chest, endowment, `chest_gift`, `chest_spent.for` | key, off by default (§3.1) |
| `--standing` | 01 §4.5 | heard-kept echo, vouched credit, aid trust | key (§3.2) |
| `--market-commission` | 04 §6.3 | 2-coin commission per meal to on-duty traders; no trader bench wage | key (§3.3) |
| `work_at for:` | 02 P1-1, P1-3a | the player's `work_at` takes `for`; `produce {food, source, for}`; no `_farmer_sells` on that unit; notes for both; the beneficiary's prompt line "Rode worked the plot for me" | default-on seam |
| Compound and deferred deals | 02 P1-2 | `plus_what` and `plus_count`; `deal_sides` up to two goods a side, coin on any side; a "later" half maps to `offer.later`, and `later_ok` widens to the world's goods | seam |
| No auto-sell for the held body | 02 P1-4, 01 D7 | `_farmer_sells` returns early when `_possessed(a)`; a new `sell_food` act sells the surplus, since `sell_at_stall` sells goods only (§3.5); the view offers "Sell N surplus food?" | seam |
| Recipient walks and `missed.other` | 02 P1-5 | `_vow_due` walks a villager to a confirmed `hand` or `come` it is owed, with a keyed keep roll (`Rng.at`); `missed` records the counterpart's place and activity at the due tick | seam |
| Today compaction, season and stock line | 05 F7, F8a | Render-time compaction of repeated "talked with" notes; one `_economy` line from `stakes.year` and `_stock_share` | unkeyed (prompt) |
| `aim_trade` settle | 05 F3b, 02 P1-3d | Trade aims end "settled" on the pair's receipt | keyed living row, **only if R1 shows re-offers under F3a** (05 D5) |

### 2.3 Client PRs B–D (after PR A's gate)

| PR | Contents | Needs |
|---|---|---|
| **B: protocol and agency** | Read E156's split view contract: `welcome.world.year` / `welcome.world.tithe` (static), everywhere-visible personal stakes `view.tithe` / `view.household` / `view.standing` signs, and plaza-only `view.chest` (chest balance and last night's reading; `notice_board.gd` accepts `view.chest` or `view.civic`); each new per-tick key registered in `VIEW_KEYS` (`asiimov/inhabitant.py:17`) and documented in `plan/player-body-spec.md:152` and `plan/client-protocol.md`. Plus ConvoStage yes/no say-back chips and the unheld cue (02 P2-5) | E156 merged |
| **C: stakes you can see** | `almanac.gd`: status-plate season clause from Day 4 and the map strip; tithe forecast from 18:00; ledger cues for your `tithe` and `alms`; **TaskDeck stakes line** (harvest stock, a promise due tomorrow, winter in N days, tithe tonight); `dawn_card.gd` (03 §2.1, §2.5) | PR B |
| **D: the ledger of you** | Journal word tallies ("Your word: 4 kept · 1 late · 0 broken · 1 made good"); People Met lines; the **Household day-book**; `chronicle.gd` (SessionArc `days`, cited turning points, 01 §7.4); `notice_board.gd` at the plaza (03 §2.2–2.4) | PR B; E157 `--civic` for "Spent at 23:50: … on the granary and the watch" |

### 2.4 Phase 2 (multi-day and season depth)

| Item | Source | Gate |
|---|---|---|
| Hearth wood and the woodpile: 1 wood per household per winter night; the chest buys for those who cannot | 01 §5.5 A, 04 §6.5 | A new bar: every household warm on at least N of the 2 winter nights with no player |
| Remedy shelf: `store_*` remedy; `store_out why "sick"` | 01 §5.5 | goods ledger includes the store |
| `work` contract clause, covering and hiring: `{kind: "work", by, to, at, units, due, for, pay}`, kept by `produce.for` | 02 P2-2, 01 §6.3 | p2's story ("cover Rodelu, hire Ande") as the acceptance test |
| Public healer stipend (about 18 a working day, `min(chest − floor, 18)`) and winter sickness (about 450‰ on winter days) | 04 §6.8, §6.7 | a chest floor (04 §10); real-minds outbreak counts |
| Guard deterrence (−400‰ on `_steal` with a guard present, same draws) and fines to the chest | 04 §6.4, 02 P2-1 | **LLM logs that contain theft**; the E154 packet has none |
| Harvest moot: `moot_open`, `propose`, `vote`, `moot_close`; ties by the lowest keyed score | 01 §5.6 | tier cut-offs re-registered (§4.10); real-minds authorship (`asiimov.authorship`) |
| Kin news at breakfast: a rule `voiced` from kin to the held body at wake | 01 §4.7 | inhabitant scope holds |
| Resumable hosted worlds plus a night fast-forward | 01 §7.3, D8 | the night mind-call count ($0) |
| The year's reckoning: standing, promises, winter, the chest's year | 01 §7.5 | C |
| `refer` claim; stall cap with a farmer counterweight; winter price reading the remaining winter; one tree per cutter; family larder; the good axe | 01 §4.6; 04 §6.6–6.10 | each re-runs this sweep at 25, 100 and 400 villagers (04 §9) |

### 2.5 Phase 3 (multi-week and world arcs; directions, not commitments)

| Direction | Source | Gate |
|---|---|---|
| Years that remember (moot plans carry; standing fades as claims age) | 01 §8 | a 4-year soak with no ledger drift |
| Offices (a keeper of the chest) | 01 §8 | real-minds authorship |
| Theft and the watch | 01 §8 | a theft-rate bar |
| Musters | 01 §8 | a fire-response rule first |

Not proposed: role changes, and shared multi-visitor worlds.

**Order of work.**
1. Now, in parallel: E156, M1 F2, C1 and C2.
2. R0, then R1, then the E156 blind read.
3. Client PR B, then PRs C and D.
4. Engine 157, with its keyed $0 read under §4.10's bars.
5. The LLM twin, and the hosted template arm (PD1 B).
6. Keys join `CORE_V2` on joon's card.
7. Phase 2.

### 2.6 Wave A's contradictions, resolved

| # | Contradiction | Resolution |
|---|---|---|
| 1 | Hosted pace: 03 §0 (1 tps) vs 01 §1.3 and 04 §4.1 (0.033) | **0.033 is the product.** 03's timeline holds for local play only (§1.2) |
| 2 | Line cost: 01 §1.3 and §7.1 (40 minutes a line; about 20 a session) vs 02 F14 and the engine | **Two pulled ticks (20 village minutes) per spoken exchange** (`say` pulls its tick at `live.py:1002-1007`, and the `said` it writes pulls the reply's at `:1085-1089`). The 40 minutes is the text harness (§1.2) |
| 3 | Chest visibility: 01 D9 (public in the view) vs 03 D5 (only at the plaza) | **Both, split by what is shown** (PD4). Plaza-only `view.chest` carries the chest balance and last night's record (no public `civic.chest` outside the plaza). Everywhere-visible `view.tithe`, `view.household`, and `view.standing` carry your own stakes and signs. Each new per-tick key needs `VIEW_KEYS` (`asiimov/inhabitant.py:17`) plus spec lines in `plan/player-body-spec.md:152` and `plan/client-protocol.md`. The tithe surprise (p1) came from the personal kind |
| 4 | Standing display: 01 §4.7 (`standing.tier` word from signs) vs 03 D4 (no overall figure) | **Signs and tallies, no tier word** in Phase 1 (PD3). E156 may compute the read for tests, and the client does not show it |
| 5 | Where `civic` and `standing` land: 01 (E156) vs this plan | **E157**, behind keys, after this read. E156 stays P0, social memory truth and view-only reads (02 §4.0's one-bump rule) |
| 6 | The watch: 01 §5.3 (Phase 2) vs 04 §6.2 (P1, ship first) | **In `--civic`, E157.** Measured: 0 unpaid wage units in 210 runs. Scale the endowment (§3.1) |
| 7 | The chest's sink: 01 §5.3 (granary → watch → woodpile → remedy shelf) vs 05 F10 and 04 §6.5 (a project stake: a 900-coin granary raising `MARKET_KEEP_DAYS`) vs 03 D7 (it should buy something visible) | **One ordered purpose list:** watch first (`min(chest, 6)`, may dip below the float), then alms and the granary above the 60-coin float in E157; woodpile and remedy shelf in Phase 2. "Projects" are Phase 2's form of the same list, chosen at the moot. Until a purpose takes the coin, `chest_spent` is labelled `"for": "upkeep"` |
| 8 | Season reach: 04 D2 (TPS 0.25 first) vs 01 D1 (harvest-day LLM pre-run) vs 04 §6.7 (calendar offset plus a provisioned stall) | **PD1**: B next, C in Phase 2, A only as a probe. A calendar offset is unneeded once B or C exists, and it measured more hunger without provisioning (04 §5.4) |
| 9 | Tithe forecast: 02 P0-6 (always in the view) vs 03 §2.1 (status plate from 18:00) vs 01 §7.1 (the dusk chapter card) | **Consistent layers.** The view always carries it (E156). The client shows it from 18:00 and in the dusk card. The dawn card reports what was paid |
| 10 | Trust ≥ 300: 01 §0 and §1.2 ("nobody reaches it") vs this read | **Seed 31 only.** Base reaches it on 33 of 40 worlds at 25 villagers (2.15 pairs a world) and on 10 of 10 at 100 |
| 11 | Commission parity: 04 (seed 31 over 24 days: 24.2 against 25.2) vs this read (76% over 7 days at 25 villagers) | **Both hold; the window differs.** Day 1 has almost no stall sales (seed 31: 0 meals; 100-villager seed 1: 9), so a 7-day window sets a near-empty commission day against a full wage day. Seed 31 here: 82% over 7 days, 96% over 24 |
| 12 | Tier calibration: 01 §4.4 (cut-offs relative to O) vs this read | **Absolute household counts** (post hoc, §4.6). A villager's standing households barely depend on village size: S ≥ 3 holds for 33% of villagers at 25 and 34% at 100 under `--standing` |
| 13 | Granary arithmetic: 01 §5.3 (no endowment; first buy on night 2; full by Day 4 dawn) vs this read (full by Day 3 on seed 31) | Different arms. This read's `civic` carries 04's 400 endowment, so it buys from night 1. Both agree the float is what lets it buy before the reserve fills |
| 14 | 01 §4.3's GOOD_KINDS includes `asked_yes`, `asked_yes_n` and `want_yes`, whose `by` is the asker | **Corrected** (registered): kept, kept_come, gave, ask_met, buy_met, trade_met. Also: 01 cites `causes[f"trust:{p}"]`, but living-3 stores `causes[str(who)]` as [tick, why, eid, detail] |
| 15 | The held body's winter: 03 §4's open question (should an idle held body stock?) vs 02 P1-4 (no auto-sell) vs 01 §6.3 (the harvest-day card) | **PD7**: the held body never trades by rule, neither selling nor stocking. The harvest-day card and the granary's kin backstop carry the risk |
| 16 | Where the aid cap lives: 01 §4.5c (the receiver's `life`) vs this harness (world state) | **01's.** `life` is snapshotted, so resume stays byte-identical |
| 17 | Harness changes after E156 (02 D8) vs 01's P bar (players must see signs and the tithe forecast) | **One tagged exception** (§6.2): the harness prints the new view fields verbatim, recorded in the run notes |
| 18 | 01 R0 (read E155 blind before any Phase 1 PR) vs E156 already in flight | **The E156 blind read subsumes it.** Same seats and template; E155's give-settles is bar B3 (§6.4) |
| 19 | 03 §2.2 (`tithe_last` only if it needs no new state) vs 01's view `civic.last_night` | **No new state.** Last night's numbers come from the events at the last midnight's tick (in tick order, bisected) |
| 20 | 04 D1 (watch, then commission, then the cap) vs 01 Phase 1 (granary plus standing) | **Merged:** three independent keys in E157. The cap waits for a farmer counterweight (04 D4) |
| 21 | Seat labels: 01 §0 (p1 Rode, p2 Oror) vs the E154 reports, 02 and 05 (p1 Oror, p2 Rode) | **The reports' labels.** The E154 task names fix them: Blind Player 1 played Oror Isrine and Blind Player 2 Rode Isvone. When reading 01's quotes, swap p1 and p2 |

---

## 3. Engine 157 spec for the three keys

Common rules:
- Every amount is an integer, and splits use `//` with the remainder in id order.
- The keys add no draws. Only P1-5's keep roll draws, and it is keyed (`Rng.at`).
- Every state change is an event with origin `rule` and its parents.
- No change to `Sim._order` or `_commit`.
- State lives in snapshots, so resume writes identical bytes.
- Keys live in `stakes`, which genesis records (`sim.py:451`). Replay, twins and the Checker's idle-turn shadow (`invariants.py:4062`) then rebuild them, which the sizing patches could not do (§4.9).

### 3.1 `--civic`

```python
stakes["civic"] = {
    "float": 60,                          # alms and the granary spend only above this (watch pays min(chest, 6) without this floor)
    "granary": {"days": 1, "kin": 1, "alms": 1},  # target = days * _day_need(); never stored, derived
    "watch": 1,                           # guards' bench wage from the chest, ahead of alms and the granary
    "endow": "max(400, 36 * guards)",     # the chest at genesis, as a number written into genesis (proposed form)
    "gift": 1,                            # give_chest at the plaza (player verb)
}
state["store"] = {"food": 0}              # the granary; in snapshots
```

| Event | Origin, actor | Data | Parents | When |
|---|---|---|---|---|
| `produce` (watch) | rule, guard | `{"coin": k, "from": "chest"}`, k = `min(chest, 6)` | `[plan_event]` | the wage branch (`sim.py:2302-2303`) |
| `receipt` | rule, guard | `{"why": "chest short", "short": 6 − k}` | `[the produce]` | only if k < 6 (never fired in 210 runs) |
| `store_in` | rule, None | `{"food", "coin", "price", "rot", "room", "chest", "store"}` | `_price_cause()` | tick % 144 == 143, before `_spoil`, on nights `_spoil` runs; b = min(rot, room, (chest − float) // price) > 0 |
| `store_out` | rule, receiver | `{"food": 1, "why": "kin" \| "alms", "store"}` | kin: `[]` (its `eat` cites it); alms: `[the failed buy]` | `_eat` left a child or elder unfed; or a non-stock buy failed "no stock" with want > 0 (shares `alms.per_day`) |
| `eat` | rule, receiver | `{"granary": 1}` | `[store_out]` | right after a kin draw |
| `chest_gift` | **rule**, giver | `{"coin": k}` or `{"food": k}`, plus `"chest"` or `"store"` | `[the act]` | `give_chest` at the plaza. The act is the player-origin event; the gift, like every receipt, is a rule event citing it. Claim `gave_chest` at RANK 2, which moves no trust (01 §5.4) |
| `chest_spent` | rule, None | today's data, plus `"for": "upkeep"` | `[]` | unchanged |

**Checker work.** Phase B (§4.9) shows which classes the keys trip today. Each line below names the class it fixes.

| Class | Fix |
|---|---|
| Coin ledger | `want_coin −= Σ chest_gift.coin` (§3.3 adds `+ Σ commission.coin`). **Not** `produce{from: chest}`: `coin_made` (`invariants.py:6342`) already sums every `produce`'s coin, the watch's included, so adding it again breaks a clean ledger. Phase B agrees: `civic` trips no coin-ledger class (§4.9). The watch is a chest-ledger term only |
| Chest ledger | `Δchest = tithed + gift − spent − alms − chest_pay − Σ store_in.coin`, where `chest_pay = Σ produce{from: "chest"}.coin`; `chest ≥ 0` |
| Food ledger | `totals()` adds `state["store"]["food"]`, so buying into the granary and drawing from it are moves inside the total |
| Store ledger | `Δstore = Σ store_in.food + gift.food − Σ store_out.food`, and `0 ≤ store ≤ target` |
| Per event | `coin == food × price` with `price` in force; `food ≤ rot` and `food ≤ room`; chest ≥ float after; alms leave chest ≥ float |
| Meal ledger | `MealLedger.see` (`invariants.py:4644-4688`) must subtract `store_in.food` from `self.stock` (because `store_in` removes `b` food from the stall before `_spoil`, which then logs only `rot − b`, otherwise leaving `self.stock` permanently high by `Σ b` and failing `MealLedger.hungry`'s `d["stall"] == self.stock` check), add `commission` shares to traders' `self.coin` under `--market-commission`, and subtract `chest_gift.coin` from the giver's `self.coin`. Phase B's single unconfirmed hunger release (tick 2118, Day 15) is the regression test case |

### 3.2 `--standing`

```python
stakes["standing"] = {"kept_heard": 25, "vouch_credit": 125, "aid_need": 600}
```

- **Heard kept.**
  - `_pass` (`sim_claims.py:246`) today calls `_heard_word` only for broke, late, broke_come and late_come. Route `kept` and `kept_come` to a new branch of `_heard_word` (`contracts.py:1963`).
  - The branch applies when: the claim's origin is a `kept` event; the hearer isn't the keeper; and the hearer holds neither `broke:{by}` nor `kept:{by}`.
  - It writes `kept:{by}` with `belief_causes` set to the relay event, and raises affinity by 25, capped at 1000.
  - **Exclusivity, wherever `broke:{by}` is written.** Pop `kept:{by}` and its cause in all three places that write it:
    - the heard-breach branch of `_heard_word` (`contracts.py:1988-1992`), which fired 2.6 times per 25-villager world;
    - the first-hand `_breach` (`:1908-1910`);
    - `_mend`'s restatement of a breach still unmended (`:1606-1611`).
  - The sizing harness cleared `kept:` only on a heard breach. Under its rules, 13 of 40 W25 combined worlds had a villager holding both `kept:p` and `broke:p` at some tick (2 still at the end of Day 7; Wave C 02 §1.6). The invariant below would fail without the other two places.
  - No new event: the change lands inside the existing relay event.
- **Vouch.**
  - `_credit` (`contracts.py:932`) and `_between_limit` (`:1053`) scale by 125% when the lender holds `kept:` and neither `broke:` nor `late:`.
  - The `plea` or offer records `"vouch": 1`, so the Checker can verify vouching never applied to a marked lender.
- **Aid.**
  - A `give_food` receipt `gave`, or an offer gift of food or a remedy, to a receiver with hunger ≥ 600 or who is ill, moves the receiver's trust by `trust_step(+1)`.
  - The move is a `life` event with why `"aided"`, citing the receipt.
  - The cap is once per (giver, receiver) per day, held as `life["aided"][giver] = day`.
  - This changes a living-3 steering rule (`TRUST_BY`, `sim_living.py:174-175`), which is why it is PD2.
- **Checker.**
  - `feel_violations` must accept the `aided` occasion: the receipt exists, the need held, and it is the first such move that day for the pair.
  - A new invariant: no holder holds both `broke:p` and `kept:p`; each `kept:p` cause carries a claim whose origin is a `kept` by p.

### 3.3 `--market-commission`

```python
stakes["market"] = {"commission": 2}
```

- **The commission.**
  - In `_buy` (`sim_economy.py:1006`), after an ok `buy_food` receipt for n > 0 meals, emit `commission {"coin": 2n, "meals": n, "to": [[id, share], …]}`, rule origin, citing the receipt.
  - On duty means a trader who is awake, at the market, not walking, at work, in its own hours, and not the buyer.
  - **Duty is read at the tick's start**, before the agent loop, not at the buy. Only that set can be re-derived by the Checker, from the pre-step snapshot `Checker.before` takes (`invariants.py:6310`). The sizing hash used duty at the buy, so the E157 read re-measures the commission under this rule.
  - The split is even, with the remainder going to the lowest ids. With nobody on duty the meal is unattended and its coin burns as today.
- **The wage.** Traders lose the bench wage (`sim.py:2302-2303`).
- **The prompt.** `_economy`'s wage line (`sim_economy.py:131`: "Working at the market pays 6 coin about every N hours") turns false for a trader under the key. It becomes "At the market you get {c} coin for each meal sold while you are at work there; there is no wage." The guard's line stays true under `--civic`: the chest pays the same 6 unless it runs short, which never happened in 210 runs.
- **Checker.** The coin ledger adds `+Σ commission.coin`. Each commission cites its buy, coin = 2 × meals, the shares sum to the coin and differ by at most 1, and nobody off duty in the tick-start set is paid. No trader `produce{coin}` appears under the key.

### 3.4 Release mechanics (as 02 §4.0, extended)

- `ENGINE_VERSION = "157"` names every key and seam.
- Behaviour changes (P1-1, P1-2, P1-4, P1-5) sit behind default-on seams, and a `no_engine_157` fixture keeps the old goldens replaying.
- The three keys are off by default, so turning them on is a separate keyed golden; default-on seams (including P1-5's keyed walks) still change the core-v2 golden in E157.
- Add a keyed golden: `--core-v2 --civic --standing --market-commission`, seed 31, 25 villagers, 2 days.
- Before merge:
  - check 1;
  - `python -m asiimov.soak --agents 100 --days 24` with all keys on;
  - `python -m asiimov.lint`;
  - `python -m pytest -q`;
  - the fixture `"engine"` bump in `client/godot/tests/fixtures/economy-1.json`.
- **The hosted template re-warms.** `StaleTemplate` re-warms on every `ENGINE_VERSION` bump, so E157, like E156, re-pays the Fly warm-up.
  - Today's t48 template: 48 ticks, about $0.006.
  - PD1 B's t624 template: 624 ticks from genesis, not 576, since the start tick is in the template's key. About $0.26–0.32 and 8–15 minutes (§1.4 B).
- **Joining `CORE_V2` is a separate PR**, after the keyed read passes §4.10's bars and joon approves.

### 3.5 Seven traps the E157 build must avoid (Wave C 02 §2.9)

Wave C 02 mapped E157 onto the code and found seven traps in this spec as merged. §1.4, §2.2 and §3.1–3.4 now avoid them; this is the checklist.

| # | Trap | Fix | Where |
|---|---|---|---|
| 1 | Adding `produce{from: chest}` to the coin ledger double counts the watch | `coin_made` (`invariants.py:6342`) already counts every `produce`. The coin terms are `+ commission` and `− chest_gift`; the watch is a chest-ledger term | §3.1 |
| 2 | Clearing `kept:` only on a heard breach | `_breach` (first-hand) and `_mend`'s restatement write `broke:` too, so all three pop `kept:` (13 of 40 W25 combined worlds co-held both) | §3.2 |
| 3 | P1-4 turns auto-sell off with no way to sell food | `sell_at_stall` sells goods only (`sim_economy.py:416-438`). Add a `sell_food` act (below) | §2.2 |
| 4 | The trader's `_economy` line keeps promising a wage | Under `--market-commission` it says what the commission pays (`sim_economy.py:131`) | §3.3 |
| 5 | `chest_gift` as a player-origin event | origin `rule`, citing the act | §3.1 |
| 6 | Duty computed at the buy, mid-tick | the tick-start duty set, which the Checker recomputes from its pre-step snapshot | §3.3 |
| 7 | Budgeting the harvest-day warm-up at 576 ticks | 624 from genesis: the t624 template is a new key | §1.4 B, §3.4, §5.1 |

**`sell_food` (P1-4's held body).** Wave C 02 §2.2 specifies it as follows; lane E2B builds it.
- It takes n ≤ the food held, at the market.
- It moves food −= n, coin += n × `_sell_price()` and stall += n.
- It emits `sell {food: n}` citing `[act, *_price_cause()]`, so the existing ledgers and `MealLedger` read it unchanged. Then a `receipt {action: "sell_food", ok, why: "sold food", food, coin}` citing the act, and `_stall_moved("sells", sell id)`.
- The view offers "Sell N surplus food?" when food > 3 + `planning_horizon_days // 2`.
- The Checker (`goods_log_violations`) checks that a held body's `sell` has a player act as its parent.

---

## 4. The 40-seed sizing read

### 4.1 Method

- **Pre-registration.** Registered at 21:39Z, before any arm ran, at HEAD 20277f3. It is reproduced verbatim in Appendix A.
- **Build.** The Fly build path: `persist.start(out, seed, N, StubMind(), "id", {}, 1, days=D, mind_kind="stub", **core_v2_stakes())`. `core_v2_stakes() == PRESETS["core-v2"].start_kwargs()` is asserted on every run. The world is stepped with `sim.step([])`, with no player and no fire.
- **Arms.** Instance patches on the Sim object after `persist.start`. Nothing in `asiimov/` was edited.
- **Coin booking.** Wrap `sim._emit` and diff every villager's coin and the chest at each emit, booking the change to that event's key (04 §1, `research/economy1/coin_flows.py`).
- **Earned.** Coin received in earning events per emit (wages, chest wages, sales to stalls and villagers, commission). This reproduces 04 §2.3's seed-31 row exactly.
- **Machine.** A shared 18-core machine at a load of 14–58 from other work, with 10 worker processes and fresh fork workers per run.

| Set | Worlds | Arms | Runs |
|---|---|---|---|
| W25 | seeds 1–40, 25 villagers, 7 days | 7 (base, civic, standing, market2, combined, combined at float 40 and 100) | 280 |
| W25L | seed 31, 25 villagers, 14 and 24 days | 7 | 14 |
| W100 | seeds 1–10, 100 villagers, 7 days | 7 | 70 |
| SOAK | seeds 1 and 31, 100 villagers, 24 days | base, combined | 4 |
| Phase B | all of the above under `invariants.Checker` | | 368 |
| Post hoc (labelled) | base under `--order shuffle`, W25 and W100 (the null twin) | | 50 |
| Post hoc (labelled) | base and market2, hunger by role at dawn, W25 and W100 | | 100 |

### 4.2 Harness validity

| Check | Result |
|---|---|
| Instrumented base reproduces 04's hashes | seed 31: `8ff86c3fe773` (7 days), `cea3db3b5373` (24 days), equal to 04 §1 |
| Coin booking reproduces 04 §2.1, seed 31, 7 days | Minted: wages 1,578, food to the stall 1,584, goods to the stall 94. Burned: food bought 886, goods bought 71, chest burn 720. Tithe 1,120. All equal |
| Earned reproduces 04 §2.3, seed 31, 7 days | Farmer 25.1, woodcutter 21.1, crafter 33.0, healer 14.4, trader 25.4, guard 19.5; ratio 2.29. Equal. (A net-per-key variant reads 1.99, because it nets crafters' and the woodcutter's trade buys against their sales) |
| Post hoc probes do not perturb | The 100 per-role runs match Phase A's hashes 100 of 100 |
| The Checker doesn't perturb | Phase B's 368 hashes equal Phase A's (§4.9) |

### 4.3 L: ledgers

0 violations in all 368 runs, every tick. The checks:
- coin;
- chest (with the chest pay and granary terms);
- food, including the store;
- the store's own ledger and bounds;
- each `store_in` (food ≤ rot, food ≤ room, coin = food × price, chest ≥ float after);
- each `commission` (coin = 2 × meals, even shares, cites its buy);
- alms above the float;
- world coin.

The 4 soaks (100 villagers × 24 days, base and combined) are included. **Pass.**

### 4.4 H: hunger (share with hunger ≥ 800 at 06:00, over the 7 dawns of the week)

| Arm | Mean %, 25 | Max \|Δ\| vs base, pts, 25 | Seeds over 2.0, 25 | Mean %, 100 | Max \|Δ\|, 100 | Seeds over, 100 | Starved % (≥ 990), 25 / 100 |
|---|---|---|---|---|---|---|---|
| base | 2.54 | – | – | 2.39 | – | – | 0.63 / 0.97 |
| civic | 2.21 | 2.86 | 2 (−2.29, −2.86) | 2.13 | 1.14 | 0 | 0.59 / 0.83 |
| standing | 2.70 | 1.71 | 0 | 2.33 | 0.29 | 0 | 0.73 / 1.00 |
| market2 | 2.59 | 2.29 | 1 (−2.29) | **2.99** | 1.14 | 0 | 0.81 / **1.23** |
| combined | 2.33 | 2.29 | 4 (−2.29 ×3, +2.29) | 2.71 | 1.43 | 0 | 0.79 / 0.93 |
| combined, float 40 | 2.33 | 2.29 | 4 | 2.71 | 1.43 | 0 | 0.79 / 0.93 |
| combined, float 100 | 2.33 | 2.29 | 4 | 2.66 | 1.14 | 0 | 0.79 / 0.97 |

**The noise floor (post hoc).** Base under `--order shuffle` against base under `--order id` gives two equally valid worlds with identical rules. One villager-dawn is 0.57 points at 25 villagers.

| | Per-seed Δ sd | Max \|Δ\| | Seeds over 2.0 | Seeds up / down |
|---|---|---|---|---|
| Null twin, 25 | 1.14 | 3.43 | **3 of 40** | 12 / 18 |
| Null twin, 100 | 0.58 | 1.14 | 0 of 10 | 5 / 2 |
| civic, 25 | 0.61 | 2.86 | 2 | **1 / 16** |
| market2, 25 | 1.06 | 2.29 | 1 | 14 / 13 |
| combined, 25 | 1.10 | 2.29 | 4 | 12 / 18 |
| civic, 100 | 0.37 | 1.14 | 0 | 2 / 6 |
| market2, 100 | 0.47 | 1.14 | 0 | **9 / 1** (mean +0.60) |
| combined, 100 | 0.66 | 1.43 | 0 | 7 / 1 (mean +0.33) |

**Reading.**
- The registered per-seed ±2.0 bar fails at 25 villagers. A pair of base worlds fails it just as often, so at this size it cannot separate an arm from chaos.
- **Two effects are real.** `civic` lowers hunger: 16 seeds fall and 1 rises at 25 villagers (mean −0.33). `market2` raises it at 100 villagers: 9 of 10 seeds rise (mean +0.60), against a null mean of +0.06.
- §4.7 locates the second effect in the traders' own households.

### 4.5 G (granary) and A (alms)

**G: the first 06:00 at which the store is at or above its target (1 day of need: 62–70 by seed at 25 villagers, 66 on seed 31; about 270 at 100).**

| Arm, size | Day 2 | Day 3 | Day 4 | Day 5 | Never in 7 days | By Day 4 (bar ≥ 80%) |
|---|---|---|---|---|---|---|
| civic, 25 | 2 | 15 | 10 | 4 | 9 | **68%** |
| combined, 25 | 2 | 16 | 7 | 4 | 11 | **62%** |
| combined float 100, 25 | 1 | 13 | 10 | 5 | 11 | 60% |
| civic, 100 | – | – | 2 | 7 | 1 | 20% |
| combined, 100 | – | – | – | 6 | 4 | 0% |

**Why it fails: supply at 25 villagers, the chest at 100.**
- **The worlds that never fill had no rot.** The 9 civic worlds that never fill were offered 0–59 food in rot over nights 1–4: seeds 5, 8, 14, 26 and 32 had none at all.
- **Farmers decide it.** Those worlds have 5–9 farmers, median 6, against a median of 9 where the store fills.
- **Rot over nights 1–4, by farmer count** (civic worlds at 25 villagers; the target is 62–70 by seed, 66 on seed 31):
  - 5–6 farmers (5 worlds): 0–24, and none fills;
  - 7 farmers (7 worlds): median 105, range 0–220, and 3 never fill;
  - 8–9 farmers (14 worlds): medians 116 and 207.5, and 1 never fills (59 rot);
  - 10–13 farmers (14 worlds): medians 249–441, and all fill.
- **Rot is the only intake, and no spoil runs on nights 5–7.** The granary takes only food that would have rotted (01's invariant).
- **Where rot was enough, the granary fills.** Among worlds offered at least the target in rot:
  - civic: full by Day 5 on 31 of 31 at 25 villagers (27 by Day 4) and 9 of 9 at 100;
  - combined: full by Day 5 on 29 of 31 at 25 villagers and 6 of 9 at 100.
- **combined's misses at 100 have two co-causes.** Day 1's watch pay spends the endowment before the granary can buy (chest lows 4–22), and `market2`'s lower tithe compounds it: `civic` hit the same 4-coin Day-1 low yet still filled 9 of 9 (§4.10).

**A: chest − float ≥ the base price (3) at the start of every tick from Day 2.** Base's float is its 400 reserve.

| Arm | Float | Worlds, 25 | Tick share (mean, min), 25 | Chest low (median, min), 25 | Worlds, 100 | Chest low (min), 100 |
|---|---|---|---|---|---|---|
| base | 400 | **0 / 40** | 0.625, 0.500 | 0, 0 | 9 / 10 | 0 |
| civic | 60 | **40 / 40** | 1.000, 1.000 | 216, 61 | 10 / 10 | 4 |
| market2 | 400 | 0 / 40 | 0.579, 0.333 | 0, 0 | 4 / 10 | 0 |
| combined | 60 | **39 / 40** | 0.998, 0.939 | 202.5, 60 | 10 / 10 | 4 |
| combined | 40 | 39 / 40 | 0.998, 0.939 | 202.5, 39 | 10 / 10 | 4 |
| combined | 100 | 39 / 40 | 0.998, 0.939 | 202.5, 99 | 8 / 10 | 4 |

- **Chest low** is taken over the whole run, at each tick's start and end, so the 23:50 chest after a granary buy counts. A tick's start here is the start of its agent loop, after that tick's midnight tithe (`sim.py:1647-1648`), so the tithe has refilled the chest by the next start. Base and market2 open with an empty chest, so theirs is the 0 at genesis. A reads the start of each tick only, as registered.
- **combined's one failing world.** Because the 23:50 granary buy is followed by the midnight tithe before the next daytime tick (`sim.py:1647-1648, 1766-1768`), a low chest on a daytime tick requires a daytime draw: either the watch paid `min(chest, 6)` (which has no float floor), or alms leaving the chest exactly at the float before the next midnight tithe. It is seed 34, and the draw is the watch's, on Day 3 (§4.8).
- **Alms are rarely needed.** Even with the net on, they paid 0.2 grants (0.5 coin) per 25-villager world a week, and 1.1 grants at 100. That matches 04 §2.1's "dead weight": the stub rarely runs short of coin.
- **The float's main job is unblocking the granary**, not paying alms.

### 4.6 S (standing tiers) and K (`kept:` beliefs)

**S, as registered** (01 §4.4 cut-offs: Trusted S ≥ (O+3)//4, Respected S ≥ (O+1)//2, Pillar S ≥ (3O+3)//4). Pooled at the end of Day 7.

| Arm | Known+, 25 | Trusted+, 25 | Respected+, 25 | Max Pillars a world, 25 | Band, 25 | Trusted+, 100 | Band, 100 |
|---|---|---|---|---|---|---|---|
| base | 88% | 29% | 3% | 0 | pass | 0% | fail |
| civic | 87% | 28% | 3% | 0 | pass | 0% | fail |
| standing | 88% | **46%** | **18%** | **3** | fail | 5% | fail |
| market2 | 88% | 29% | 4% | 1 | pass | 0% | fail |
| combined | 89% | **47%** | **20%** | **7** | fail | 5% | fail |

**Why.**
- At 100 villagers O ≈ 33, so the cut-offs are 9, 17 and 25 households, which nobody reaches.
- With the key on, a single heard `kept:` makes a household "stand", so 25-villager worlds overshoot.
- In absolute households the distribution barely moves with size. Under `--standing`, the share with S ≥ k at 25 / 100 villagers:

| S ≥ | 1 | 2 | 3 | 4 | 5 | 6 | 8 |
|---|---|---|---|---|---|---|---|
| standing, 25 | 68% | 51% | 33% | 18% | 10% | 4% | 0.4% |
| standing, 100 | 68% | 47% | 34% | 23% | 17% | 11% | 6% |
| base, 25 | 66% | 36% | 11% | 3% | 0.5% | 0% | 0% |
| base, 100 | 66% | 39% | 18% | 8% | 3% | 1% | 0.2% |

**Post hoc cut-offs (labelled; to register for E157).** Known: S + W ≥ 1, or spoken of. Trusted: **S ≥ 4**. Respected: **S ≥ 6**. Pillar: **S ≥ max(8, (O+1)//2)**. Cloud unchanged.

| Arm | Known+, 25 / 100 | Trusted+, 25 / 100 | Respected+, 25 / 100 | Max Pillars, 25 / 100 | Band |
|---|---|---|---|---|---|
| standing | 88% / 86% | 18% / 23% | 4% / 11% | 1 / 0 | **pass at both** |
| combined | 89% / 87% | 21% / 25% | 4% / 12% | 1 / 1 | **pass at both** |
| base | 88% / 87% | 3% / 8% | 0% / 1% | 0 / 0 | below the floor, as expected without the key |

**Trust ≥ 300** ("You trust them") is reachable at base, contrary to 01's seed-31 reading.

| Arm | Worlds with a pair, 25 | Pairs a world, 25 | Pairs a world, 100 |
|---|---|---|---|
| base | 33 / 40 | 2.15 | 3.6 |
| standing | 34 / 40 | 2.75 | 5.4 |
| combined | 36 / 40 | 3.05 | 4.5 |

**K.** Per world, end of Day 7.

| Arm | Median holds ≥ 1 `kept:`, 25 (bar ≥ 80%) | `kept:` beliefs (holders), 25 | `broke:` beliefs, 25 | Kept / broke claims, 25 | Median ≥ 1, 100 | `kept:` / `broke:` beliefs, 100 | Kept / broke claims, 100 |
|---|---|---|---|---|---|---|---|
| base | 0 / 40 | 0 | 32.2 | 35.9 / 45.3 | 0 / 10 | 0 / 567 | 71.6 / 714 |
| standing | **37 / 40 (92%)** | 36.0 (16.0) | 32.1 | 36.8 / 45.2 | 8 / 10 | 104 / 571 | 72.7 / 721 |
| combined | **35 / 40 (88%)** | 39.5 (16.3) | 28.5 | 38.6 / 42.5 | 6 / 10 | 105 / 594 | 72.2 / 701 |

**What the mechanism did**, per 25-villager world a week under `standing`:
- 38.6 heard-kept echoes;
- 20.1 echoes blocked by a held `broke:` or `kept:`;
- 2.6 `kept:` beliefs undone by a heard breach;
- 8.5 aid moves (the cap bit 0.1 times);
- 6.0 vouched pleas;
- 0 vouched credit, because credit asks are rare under the stub.

At 100 villagers bad news still outnumbers good roughly 10:1 in claims. That is P6's intended asymmetry, and more.

### 4.7 Economy

**Per day, pooled means.** "Poorest trader" is the lowest single trader in any world.

| Arm, size | Minted/day (Δ) | Chest burned/day (Δ) | Chest pay/day | Unpaid units | Trader earned/day (vs base) | Poorest trader | Unattended meals | Pay ratio: mean, worst, worlds ≤ 2.5 |
|---|---|---|---|---|---|---|---|---|
| base, 25 | 451 | 96 | – | – | 26.4 | 11.1 | 31.3% | 2.39, 5.20, 29/40 |
| civic, 25 | 379 (−16%) | 58 (−39%) | 73 | 0 | 26.5 (100%) | 11.1 | 31.4% | 2.41, 5.20, 29/40 |
| standing, 25 | 450 (0%) | 96 (0%) | – | – | 26.3 | 11.1 | 31.4% | 2.40, 5.38, 29/40 |
| market2, 25 | 361 (−20%) | 82 (−14%) | – | – | **20.2 (76%)** | 5.1 | 24.9% | 2.24, 4.69, 28/40 |
| combined, 25 | 290 (−36%) | 46 (−52%) | 73 | 0 | 19.9 (75%) | 6.0 | 24.7% | 2.29, 4.46, 28/40 |
| base, 100 | 1,772 | 524 | – | – | 24.5 | 12.9 | 15.5% | 1.93, 3.24, 8/10 |
| civic, 100 | 1,537 (−13%) | 241 (−54%) | 236 | 0 | 24.6 (101%) | 8.6 | 15.4% | 1.93, 3.24, 8/10 |
| market2, 100 | 1,393 (−21%) | 486 (−7%) | – | – | 22.8 (93%) | **2.1** | 7.2% | 1.88, 2.95, 8/10 |
| combined, 100 | 1,162 (−34%) | 210 (−60%) | 234 | 0 | 22.5 (92%) | **2.0** | 7.9% | 1.88, 2.93, 8/10 |

- The 400 endowment is counted separately (one-time), not in minted/day.
- "Unattended meals" in base and civic is counted with the same on-duty rule, but no coin depends on it there.

**Hunger by role at dawn (post hoc), base → market2.**

| Size | Trader | Trader households | Child | Elder | Guard | Healer | Hungry villager-dawns |
|---|---|---|---|---|---|---|---|
| 25 | 1.72 → 2.23% | 2.61 → 2.75% | 7.82 → 7.14% | 1.87 → 2.58% | 3.26 → 2.94% | 3.17 → 3.49% | 178 → 181 |
| 100 | **2.10 → 4.00%** | 2.39 → 3.19% | 3.38 → 4.14% | 1.86 → 2.90% | 2.83 → 3.63% | 2.60 → 3.57% | **167 → 209** |

**Commission at 100 villagers costs the traders' own households.**
- Many traders split the pot, the poorest earns 2 a day, and a wage-less Day 1 opens the week short.
- Over 24 days the picture turns. In both soaks, combined paid traders more than base (seed 1: 28.3 vs 22.8; seed 31: 23.4 vs 18.3) and lowered hunger (4.88 → 3.92% and 5.17 → 3.25%).
- Harvest day carries the commission (238 of the week's 418 on seed 31, §4.8), and 24 days hold three harvest days against one in 7. That is the likely reason, not yet isolated.
- **The window decides the verdict, so the E157 read must cover 14 days or more** (§4.10).

**Role pay, seed 31, 25 villagers, 7 days** (earned per head per day):

| Arm | Farmer | Woodcutter | Crafter | Healer | Trader | Guard | Best/worst | Hash |
|---|---|---|---|---|---|---|---|---|
| base | 25.1 | 21.1 | 33.0 | 14.4 | 25.4 | 19.5 | 2.29 | `8ff86c3fe773` |
| civic | 25.3 | 21.6 | 33.4 | 13.7 | 25.7 | 19.7 | 2.43 | `1409d52dcd73` |
| standing | 25.1 | 21.6 | 33.0 | 14.4 | 25.4 | 19.5 | 2.29 | `fa51ceb3a844` |
| market2 | 25.9 | 24.6 | 31.4 | 14.1 | 20.8 | 19.1 | 2.23 | `6d3792ea2d48` |
| combined | 26.0 | 24.6 | 31.0 | 14.5 | 19.9 | 19.3 | 2.14 | `777a08e24062` |

Pooled over 40 worlds at 25 villagers, base pays farmer 21.2, woodcutter 21.8, crafter 21.9, trader 26.4, guard 21.2 and healer 20.5. `market2` moves only the trader, to 20.2.

**What the civic mechanism did**, per world a week:

| Size | Guard pay from the chest | Into the granary | Nights with a buy | Kin meals | Food alms | Spoiled |
|---|---|---|---|---|---|---|
| 25 | 508 coin | 54.8 food (164 coin) | 2.9 | 3.4 | 0 | 194 → 141 (−27%) |
| 100 | 1,650 coin | 245.5 food (736.5 coin) | 2.7 | 14.1 | 0 | 585 → 344 (−41%) |

### 4.8 Seed 31 (the Fly world) by day, and the long runs

**combined, seed 31, 25 villagers.** Base values are in brackets where they differ.

| Day | Tithe | Chest burned | Guard pay | Into granary (coin) | Kin meals | Store at dawn | Chest at dawn | Commission | Meals bought | Kept / breach | Aid moves | Hungry at dawn |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 0 | 78 | 6 (18) | 0 | 0 | 400 [0] | 0 | 0 | 2 / 0 | 0 | 0 |
| 2 | 101 [115] | 0 | 66 | 60 (180) | 0 | 6 | 405 [115] | 32 | 16 | 6 / 2 | 1 | 0 |
| 3 | 138 [157] | 0 | 78 | 1 (3) | 1 | 66 | 297 [272] | 60 | 42 | 4 / 1 | 0 | 0 |
| 4 | 172 [189] | 0 [61] | 72 | 3 (9) | 3 | 66 | 388 [461] | 42 | 24 | 7 / 2 | 2 | 1 |
| 5 (harvest) | 199 [210] | 0 [210] | 108 | 0 | 1 | 66 | 506 [610] | **238** | 159 | 1 / 0 | 0 | 0 |
| 6 (winter) | 224 [222] | 150 [222] | 72 | 0 | 0 | 65 | 622 | 8 | 4 | 1 / 0 | 1 | 0 |
| 7 (winter) | 218 [227] | 152 [227] | 66 | 0 | 4 | 64 | 612 [627] | 38 | 31 | 4 / 2 | 1 | 0 |

- The week's burn falls from 720 to 302.
- The granary takes 70 food (210 coin) and is full from Day 3.
- Harvest day pays the traders 238 coin of commission.
- **How days are labelled.** A night's tithe lands at midnight (`sim.py:1647-1648`), so it is listed under the day it opens. The chest's spend, the granary buy and the spoil run at 23:50 (`sim.py:1766-1768`), so they are listed under the day they close.

**Long runs, seed 31, 25 villagers** (hunger: mean over all dawns, winter dawns in brackets):

| Arm | 14 days: hungry | 14 d: trader/day | 14 d: ratio | 24 days: hungry | 24 d: trader/day | 24 d: ratio | A tick share, 14 d / 24 d | Granary at the end, 14 d / 24 d |
|---|---|---|---|---|---|---|---|---|
| base | 2.86 (2.00) | 25.3 | 2.09 | 3.50 (2.67) | 25.2 | 1.86 | 0.85 / 0.91 | – |
| civic | 2.29 (0.00) | 25.0 | 2.27 | 2.83 (0.67) | 24.7 | 1.91 | 1.00 | 62 / 66 |
| standing | 2.29 (0.00) | 25.1 | 2.01 | 4.00 (0.67) | 24.8 | 1.99 | 0.85 / 0.91 | – |
| market2 | 1.43 (2.00) | 23.0 | 2.07 | 2.50 (2.67) | **24.3 (96%)** | 1.80 | 0.85 / 0.91 | – |
| combined | **0.86 (1.00)** | 24.2 | 1.86 | **2.00 (1.33)** | 23.5 (93%) | 1.83 | 1.00 | 65 / 66 |

- The 24-day base hash is `cea3db3b5373`, equal to 04's, and its ratio of 1.86 and market2's 1.80 match 04 §5.3. market2's trader pay is 24.3 here and 24.2 in 04.
- Float 40 and 100 are byte-identical to 60 on both long runs. The float never binds on these two runs, so every day's checkpoint matches, not only the end (Wave C 02 §1.2).

**Soaks, 100 villagers, 24 days** (bar L at 100): L = 0 and 0 unpaid on all four.

| Seed | Arm | Hungry (winter) | Trader/day | Ratio | Minted/day | Burned/day | Granary at the end | Chest low |
|---|---|---|---|---|---|---|---|---|
| 1 | base | 4.88 (4.83) | 22.8 | 2.05 | 1,757 | 821 | – | 0 |
| 1 | combined | 3.92 (2.67) | 28.3 | 2.22 | 1,231 | 613 | 264 | 60 |
| 31 | base | 5.17 (6.00) | 18.3 | 1.91 | 1,577 | 737 | – | 0 |
| 31 | combined | 3.25 (3.00) | 23.4 | 1.86 | 1,244 | 634 | 258 | 61 |

**Float variants and guard-pay safety.**
- Float 40 ends in the same state as 60 (equal end hashes) on 40 of 40 worlds at 25 villagers and 7 of 10 at 100; float 100 does on 36 of 40 and 7 of 10.
- *(Corrected, Wave C 02 §1.)* The paths are not identical.
  - At 25 villagers the float binds the Day 2 and Day 3 granary buys on seeds 33 and 34 (2 of 40 worlds; at 100 villagers it binds on 9 of 10).
  - So those worlds' Day 2–3 checkpoints differ, until the same rot fills the store by Day 5.
- That is why §4.5's chest low follows the float: 60, 39 and 99, all on seed 34.
  - The Day 2 buy spends the chest to the float, and Day 3's watch pay takes it to the float or one under by 15:10.
  - A, which is measured against the float, fails the same 53 ticks of seed 34's Day 3 (15:10–23:50) at every float: 1 − 53/864 = 0.939.
- A at 100 villagers: 10 of 10 at floats 40 and 60, 8 of 10 at 100.
- Unpaid wage units are 0 at every float.
- The 4-coin chest low at 100 villagers falls on Day 1, before the float can matter. Seed 5's 14 guards drew 396 of the 400 endowment; seeds 2 and 10 drew 378 and 384.
- At 100 villagers Day 1's guard bill ran 20.0–28.3 coin a guard. At 25 villagers it reached 42 a guard (seed 16: 3 guards, 126 coin), well inside the 400 floor. The heaviest single guard-day anywhere was 48 (8 wage units).
- Hence §3.1's proposed `max(400, 36 × guards)`, which the E157 read must measure.

### 4.9 Phase B: the engine's Checker on the same 368 runs

The same 368 runs again, each under `invariants.Checker`, which checks every tick: 1,436 s on 10 processes.

| Result | Value |
|---|---|
| Hashes equal to Phase A | **368 of 368.** The Checker doesn't perturb a run, and Phase A reproduces |
| `base` | **Clean on 54 of 54 runs** (W25 40, W25L 2, W100 10, soaks 2). The registered secondary bar passes |
| A control | market2 on seeds 28 and 29 at 25 villagers (worlds with no trader) is byte-identical to base and reads clean |
| Every other arm run | 0 clean |

**The classes**, counted as the runs that show each one:

| Class (the Checker's words) | Cause | civic | standing | market2 | combined, all floats |
|---|---|---|---|---|---|
| `chest ledger` | Guard pay and granary buys are outside the Checker's `Δchest = tithed − spent − alms` (`invariants.py:6363`) | 52 / 52 | – | – | 158 / 158 |
| `food ledger` | Granary food is outside the Checker's food totals (`:6358`) | 46 / 52 | – | – | 140 / 158 |
| `coin ledger` | Commission coin, and the trader wage that is no longer paid (`:6360`) | – | – | 50 / 52 | 152 / 158 |
| "a feeling trust … the ledger doesn't give"; "its feelings are not what the log gives" | Aid moves (why `aided`) are not in the Checker's trust ledger (`:4976`, `:4997`) | – | 52 / 52 | – | 158 / 158 |
| "a promise decided as the log doesn't give" | One hunger release (`cause: hungry`) that the Checker's `MealLedger` (`:4632`) does not confirm. It came in one soak run: combined, seed 31, 100 villagers, 24 days, tick 2118 (not isolated; likely `store_in` removing food from the stall without updating `MealLedger.stock`, plus commission coin) | – | – | – | 1 run |
| Replay shadow: "a want trigger {reconnect} the log doesn't give"; "direct exchanges or reconnect cooldowns differ from the log" | See below | 48 / 52 | 51 / 52 | 50 / 52 | 158 / 158 |
| Replay shadow: "cannot recover idle turns" | See below | 39 / 52 | 51 / 52 | 50 / 52 | 158 / 158 |

**The replay shadow.**
- `_IdleTurns` (`invariants.py:4062`) rebuilds the world from genesis to recover idle decision points. It applies no in-process patch, so on a patched arm it diverges.
- `_reconnect_ok` (`:4108-4111`) takes who is nearby from that shadow. Once it diverges, every later reconnect trigger is unverifiable, and the per-agent reconnect check repeats on every tick.
- That repetition is why message counts reach the hundreds of thousands. The table therefore counts runs, not messages.
- Genesis records the stakes (`sim.py:451, 550-559`). Keys written as engine stakes are rebuilt by the shadow like any core-v2 stake: base reads 54 of 54 clean.

**Reading.**
- The registration predicted the ledger lines and `feel`, and both appear.
- It did not predict the replay shadow, or the one meal-ledger release.
- The tick-2118 hunger release was **not isolated** during the sweep. Its likely cause is `store_in` removing food from the stall before `_spoil` without updating `MealLedger.stock` (`invariants.py:4644-4688`), plus commission coin under `--market-commission`; E157's Checker fix and regression test must verify all classes (including `MealLedger`) at 0.
- The E157 Checker work (§3) targets these rows, and E157's L bar needs all of them at 0 with every key on.

### 4.10 What the read changes, and the bars the E157 keyed read must pass

**Registered now, before E157's read.** Every bar runs at 25 and 100 villagers, over 7 and 14 days, with the null twin as the reference.

| Bar | Was | Becomes | Why (this read) |
|---|---|---|---|
| L | own ledgers 0 | own ledgers 0 **and** the engine Checker 0 with every key on, including the 24-day soak at 100 | Phase B's classes are what the Checker work in §3 targets |
| H | per seed within ±2.0 | **pooled mean Δ ≤ +0.5 pt** at each size; and no more seeds rising by more than 2.0 than the null twin has moving by more than 2.0 either way (3 of 40 at 25; 0 of 10 at 100). Falls are not failures | The two-sided per-seed bar sits inside the noise at 25 villagers (§4.4) |
| G | full by Day 4 on 80% | on every world offered at least the target in rot over nights 1–4: **≥ 90% of target by Day 5 dawn**; Day 4 reported | Rot supply decides fill (§4.5) |
| A | unchanged | unchanged | passes |
| S | 01's relative cut-offs | **absolute cut-offs** (Trusted 4, Respected 6, Pillar max(8, (O+1)//2)), same band | §4.6 |
| K | unchanged | unchanged | passes |
| Commission | trader pay ≥ 80% over 7 days | trader pay ≥ 80% over **14 days**; **the poorest trader ≥ half of base's poorest** (11.1 at 25 villagers, 12.9 at 100); trader-household hunger at 100 within +0.5 pt of base | §4.7 |
| Guard pay | 0 unpaid | 0 unpaid, **and the chest never below one wage (6) before the first tithe** | The 4-coin low at 100 villagers |

**Today's arms scored against these bars** (post hoc, for orientation only; the E157 read scores the real code). H′ shows the mean Δ at 25 / 100 villagers.

| Bar | civic | standing | market2 | combined |
|---|---|---|---|---|
| H′ | pass (−0.33 / −0.26) | pass (+0.16 / −0.06) | **fail at 100** (+0.04 / **+0.60**) | pass (−0.21 / +0.33; 1 seed rises more than 2.0 at 25) |
| G′ | pass (31 of 31; 9 of 9) | – | – | pass at 25 (31 of 31); **fail at 100** (7 of 9: seeds 5 and 10, where Day 1 left 4 and 16 coin) |
| S′ | – | pass at both | – | pass at both |
| Commission | – | – | **fail**: poorest trader 5.1 and 2.1; trader households +0.80 pt at 100 | **fail at 100**: poorest trader 2.0 (6.0 at 25 passes; households not measured) |
| 14-day trader pay (seed 31 only) | – | – | 91% | 96% |
| Guard pay′ | **fail at 100** (chest low 4, on Day 1) | – | – | **fail at 100** (4) |

The two guard-pay failures stem from Day 1's watch pay draining the flat 400 endowment. `combined`'s G′ miss at 100 villagers has **two co-causes**: `civic` hit the same 4-coin Day-1 low yet still filled 9 of 9, so `market2`'s lower tithe compounds Day 1's watch draw. The scaled endowment targets the Day-1 drain.

Joining `CORE_V2` also needs the LLM twin of seed 31 (04 §9: on-duty coverage is a mind behaviour) and joon's approval.

### 4.11 Caveats

- **StubMind is not the product's mind** (AGENTS.md).
  - It never steals and never strikes talk deals as an LLM does.
  - Its work hours are fixed by traits (04 §1).
  - So on-duty coverage, aid frequency and gossip volume are stub behaviours.
  - Every arm changes a rule's ledger, never a mind's choice.
- **There is no player.**
  - The kin backstop for the player's household is the granary's main intended draw, and it is unexercised: `_stock_for_winter` skips only a held body, and no body was held.
  - `chest_gift` is unmeasured.
  - Food alms never fired, because the stub's stall never runs dry.
- **These are patches, not the engine.**
  - Arms are in-process patches. E157's real code may order events differently within a tick, which changes trajectories but not the ledgers.
  - The engine Checker's replay shadow re-simulates without the patches, so on patched arms it reports a reconnect and idle-turn chain (§4.9). Keys written as engine stakes avoid this. The ledger, `feel`, and `MealLedger` classes (including the unisolated tick-2118 hunger release, likely `store_in` stall-stock drift plus commission coin) are the Checker work E157 owes.
- **Chaos.** Every arm changes the trajectory, so per-seed deltas include divergence noise. The null twin sizes it; pooled and sign readings are the evidence.
- **Windows.** 7 days hold one harvest and one winter. The commission and granary verdicts differ between 7 and 24 days (§4.7, §4.8).
- **What the tier read is.** It is computed from true state at the end of Day 7: a design read for calibration and for the Phase 2 moot gate. It is not what the player sees (signs, 01 §4.7).
- **Load.** Wall times are not comparable across runs, because the machine was shared at a load of 14–58.

---

## 5. Decisions

### 5.1 For joon: product decisions

| # | Decision | Options | Recommendation | Evidence | Merges |
|---|---|---|---|---|---|
| **PD1** | **How a hosted visitor meets the season** | A: TPS 0.25. B: a harvest-day template warmed by the LLM. C: resumable worlds plus a night fast-forward. Or Day 1 as today | **Day 1 for the E156 read; B next; C in Phase 2. A as a probe only** | At 0.033 an idle session ends at 22:50 on Day 1. A puts winter 12 s before the cap and costs about 7.6× the mind turns. B is paid once per `ENGINE_VERSION`: $0.26–0.32 and 8–15 minutes a warm-up of 624 ticks (raise `ASIIMOV_WARM_WAIT` and hold `min_machines_running = 1` while it warms; re-warms on E156/E157 bumps). C gives one village day per visit, at $0.003–0.006 a skipped night (§1.4) | 01 D1, D8; 04 D2 |
| **PD2** | **Does doing good count?** Aid moves trust; help for someone else's work | Yes, keyed, once per pair per day / affinity only. Help as a tag now and a `work` clause later / talk only | **Yes to both.** Aid trust in `--standing`; `work_at for:` in E157 (P1-1); the `work` clause (covering and hiring) in Phase 2 | Aid fired 8.5 times per 25-villager world a week, and the cap almost never bit. It is a living-3 steering change, hence your sign-off | 01 D4; 02 D5; 05 D1 |
| **PD3** | **How standing is shown** | Signs and tallies only / a tier word / numbers | **Signs (grouped by household), tallies ("Your word: 4 kept · 1 late"), one line per person. No tier word, no numbers, no mastery stats** | The private scope is the product's honesty (01 P3). The tier cut-offs needed recalibrating even as a design read (§4.6) | 01 D2, D10; 03 D4 |
| **PD4** | **What the tithe buys, and where it is seen** | Burn above the reserve (today) / ordered purposes / a project stake. View: public / plaza only | **Ordered purposes:** the watch first (`min(chest, 6)`, may dip below the float), then alms and the granary above the 60-coin float (E157), then the woodpile and remedy shelf chosen at the Phase 2 moot. **Balance at the plaza board (`view.chest`); your own stakes everywhere (`view.tithe`, `view.household`, `view.standing`)** | civic cuts the burn by 39% at 25 villagers and 54% at 100, pays 508 coin a week to the watch, and saves 27–41% of rot. Alms become affordable from Day 2 on 40 of 40 worlds | 01 D5, D9; 03 D5, D7; 05 D4 |
| **PD5** | **Role economy: traders on commission, guards on the chest** | Commission 2 / wage. Guards: chest / minted. Deterrence later | **Guards on the chest: yes.** **Commission: ship keyed, and decide after the 14-day read and the LLM twin.** Deterrence and fines only after real logs show theft | Guards: 0 unpaid; a thin Day-1 margin at 100. Commission: 76% of base trader pay over 7 days, 96% over 24 (seed 31); nearly doubles traders' own hunger at 100 over 7 days, while village hunger fell in the 24-day `combined` soaks (includes `--civic`; commission's own 24-day effect not yet isolated, §4.7) | 04 D3, D6 |
| **PD6** | **How winter bites** | Hearth wood / cut the carry-over / gentle | **Gentle in Phase 1** (household card plus the granary kin backstop). **Hearth wood and winter sickness with a healer stipend in Phase 2.** Keep the rot subsidy until farmers have a counterweight | Winter is inert at 25 villagers (01 §0, 04 §4.4). combined lowers winter-dawn hunger on seed 31 over 24 days (2.67 → 1.33%) | 01 D6; 04 D4, D5 |
| **PD7** | **The held body is the player's** | No rule trading for a held body / auto-sell and auto-stock / a setting | **No auto-sell and no auto-stock.** The client prompts instead ("Sell 3 surplus food?", "Lay in winter food: 6 · you hold 4"). Auto-sell stays available as a setting | p1 lost food to auto-sell ("Sold 3 surplus food", unasked, "which left me short later"). The harvest-day card and the granary cover the unstocked household | 01 D7; 02 P1-4; 03 §4 question |
| **PD8** | **Good news travels; bad news stays louder** | heard-kept 25 with RANK unchanged / 50 / raise kept's RANK | **25, RANK unchanged (4:1 against a heard breach)** | K passes (92% of seeds). At 100 villagers broke claims still outnumber kept roughly 10:1 | 01 D3, P6 |

**Also needs your approval (paid reads, in order):**
1. R1 (about $0.07, §6.3).
2. The E156 blind read (3 seats, §6.2): **about $0.14**.
   - E154's seats spanned 68–172 ticks (48→116 to 48→220), about 530 calls and $0.135.
   - Add a 40-call re-warm of the t48 template, which the engine bump makes stale ($0.006).
   - $0.10–0.18 at ±30% for E156's prompt changes, ≤ $0.20 at list. It is player-paced: the minds take 1–2 s a tick, far under Fly's 30 s.
3. The LLM twin of seed 31 for the economy keys (04 §9): **about $0.90–1.20**.
   - That is two 7-day worlds of 1,008 ticks × 25 villagers, each $0.46–0.58 and 13–26 minutes uncapped; ≤ $1.60 at list.
   - The twin serves recorded outputs only while prompts match, and the keyed arm diverges on Day 1, so it pays for nearly all of both.
4. If PD1 is B, the harvest-day template warm-up: **about $0.26–0.32 and 8–15 minutes** (≤ $0.45 at list).
   - That is 624 ticks (576 past today's tick-48 template) × 25 villagers, once per `ENGINE_VERSION`, so again on each of E156 and E157.
   - Deploy it with `ASIIMOV_WARM_WAIT` raised (Wave C 02 suggests `"2400"`) and `min_machines_running = 1`, then revert once the template reaches tick 624 (§1.4 B, trap 5).
   - `/healthz` now answers 200 while it warms, so the 240 s grace stays.

**How these are priced** (Wave C 02 §3; $0: logs and spend already on disk, no model called).
- **Rate.** $0.209 per million engine-estimated prompt tokens, output included, measured from E154's recorded OpenRouter spend ($0.1417 for 570 calls). List prices put the ceiling at about $0.29/M.
- **Calls.** 1.4–2.2 a tick by day and 0.31–0.56 by night.
- **Wall time.** Uncapped, 1–2 s a day tick and 0.31–0.56 s a night tick, with a tick's calls concurrent.

### 5.2 Settled engineering defaults (no decision needed)

| Default | Source |
|---|---|
| E156 is P0, social memory truth and view-only reads, as one bump. E157 is P1 plus the three keys | 02 D1 (adapted), §2.6 #5 |
| The acceptance guard is lexical and recorded as `guard` | 02 D2 |
| `_give` mirrors `_offer_gift`'s settle-first head | 02 D3 |
| An unanswered ask lapses ("no answer"), with no claim | 02 D4 |
| Help-for is a tag plus facts in E157; the `work` clause comes in Phase 2 | 02 D5 |
| At most two goods a side, with coin on any side | 02 D6 |
| Default-on seams, then retire E154 and E155 seams once the rerun confirms them | 02 D7 |
| Harness fixes after the first E156 read, except the tagged view-fields print | 02 D8, §6.2 |
| Deferred deck reveal; `intro_on = false` on a drop; one batch sound a frame, by rank | 03 D1–D3 |
| The chronicle lives in memory, with no protocol work before evidence; the season clause shows only from Day 4; goods-moving starters take two presses | 03 D6, D8, D9 |
| Order: legibility, then the watch, then the commission, with the stall cap gated on a farmer counterweight | 04 D1, D4 |
| Makers count as known for the core-memory gate (makers only) | 05 D2 |
| The engine owns the ledger lane of recall (`memory_records` reworked), not v3 | 05 D3 |
| F3a now; F3b only if R1 shows re-offers | 05 D5 |
| No XP and no mastery stats; mastery is tools, inputs and regulars | 01 D10, 01 §6.4 |
| Tier read: absolute cut-offs, registered for E157 (post hoc) | §4.6 |
| Granary: rot-only intake, target 1 day of need, the fill bar judged on supply | §4.5 |
| Chest endowment: `max(400, 36 × guards)` (proposed; measured in the E157 read) | §4.8 |
| The aid cap lives in the receiver's `life` | 01 §4.5c |

---

## 6. After Engine 156: the blind playtest protocol and R1

### 6.1 Order

| Step | What | Cost |
|---|---|---|
| 1 | **R0** (05 §6): unit tests and invariants; check-1 with the new rules (every class 0, `unknown/*` 0); a prompt-rebuild harness over the three E154 logs (counters in §6.4) | $0 |
| 2 | **R1**, the fixed-prompt re-ask (§6.3) | about $0.07 |
| 3 | **The E156 blind read** (§6.2) | about $0.14 ($0.10–0.18; ≤ $0.20 at list): 3 seats of 68–172 ticks, as E154's, plus the t48 re-warm |
| 4 | Client: the web-client AI playtest (03 §0) after PR A; PRs B–D | about $0 to small |
| 5 | **The E157 keyed read** (§4.10 bars) | $0 |
| 6 | The LLM twin of seed 31 with the keys | about $0.90–1.20 (≤ $1.60 at list): two 1,008-tick worlds at 25 villagers, 13–26 min each |
| 7 | If PD1 is B: the harvest-day template, warmed on Fly (§1.4 B) | about $0.26–0.32 and 8–15 min per `ENGINE_VERSION` (≤ $0.45 at list) |

The costs use E154's measured rate, with list-price ceilings (§5.1, "How these are priced").

### 6.2 The E156 blind playtest protocol

- **Build.** `main` plus E156, plus M1's F2 in R1's winning configuration. No E157 keys.
- **World.** The Fly template recipe: seed 31, 25 villagers, `core_v2_stakes()`, `gemma-4-31b-it` with `fly.toml:16-18`'s settings, warmed to tick 48. It is identical to E154's except for Engine 156 and Mind v3 F2.
- **Seats.** The same three bodies: p1 Oror Isrine (farmer), p2 Rode Isvone (trader), p3 Anbalu Mika (woodcutter). Each is played by a fresh blind agent with E154's instructions and report template, about 30 commands each (E154: 25–32).
- **Harness.** E154's text harness, unchanged (02 D8), with one tagged exception: it prints the view's new fields verbatim on the status line (the tithe forecast, and `chest`, `household` and standing signs if E156 ships them). Without that, P0-6 and 01's P bar cannot be read. The exception goes in the run notes.
- **Registration.** Write §6.4's measures and targets to a dated file before the first seat starts. Any measure added later is labelled post hoc.
- **Counting.**
  - Each measure is counted from the logs by event id, with a script where the measure is mechanical.
  - "Thanks for help that never happened" and "names a sign unprompted" are judged by reading, by two readers. A disagreement goes in the report.
- **Read.** Each measure against its E154 baseline. If P0 meets every target, start P1-1 and P1-2, and rerun p2's story ("cover Rodelu, hire Ande") as E157's acceptance test (02 §6).

### 6.3 R1: the fixed-prompt re-ask (05 §6)

- **Prompts:** the exact E154 prompts, rebuilt from the replayed state:
  - Vonene at t195, t198 and t214 (re-offering a hoe already sold);
  - Rodelu at t59 (thanks for field cover that never happened);
  - Samiel at t97 (can't name a woodcutter);
  - Rika at t109 (a false "me as well").

  05's caveat: if `ReplayMind` refuses a changed prompt, key outputs by request order, or rebuild prompts from the replayed state.
- **Arms.**
  1. As shipped (the E155 prompt and the v3 block as recorded).
  2. With F2–F6: M1's F2, plus E156's F3a, F4, F5 and F6 lines over the same state.
  3. Arm 2 with the v3 salt and stance removed (`--v3-no-salt --v3-no-stance`).
- **Sampling:** prod settings: `gemma-4-31b-it`, temperature 0.7, reasoning off. N = 20 per prompt per arm: 6 × 3 × 20 = **360 calls**, about 0.4–0.6M tokens, **about $0.07** (05's estimate).
- **Decision.**
  - F2 ships to prod if arm 2 meets every bar and arm 3 is no worse.
  - F3b is built only if Vonene's re-offers miss the bar under F3a (05 D5).
  - Arm 1 measures each blunder's true baseline rate, since each was seen once.

### 6.4 Baseline vs target

**The E156 blind read** (3 seats, about 30 commands each):

| # | Measure | E154 baseline | Target | Source |
|---|---|---|---|---|
| B1 | Unheld lines whose spoken reply accepts a deal | 0 spoken; 1 of 5 mind texts would be spoken at HEAD (p1#871) | 0 | 02 §6, P0-1 |
| B2 | Spoken lines containing "one thing at a time" or "from one line" | 4 (p1#625, p1#872, p2#764, p3#637) | 0 | 02 §6, P0-1 |
| B3 | A breach after a matching delivery | 2 (p3#1963; the p1 commitment never closed) | 0 | 02 §6, P0-2 (and E155) |
| B4 | `trade_refused` claims with no answer from the player | 4 (p3#1585, #1586, #1824, #1825) | 0 | 02 §6, P0-4 |
| B5 | Thanks for help that never happened | 1 (p2#574) | 0 (two readers) | 02 §6, 05 F4 |
| B6 | Supply asks to a resting player | 2 (p3#1551, #1552) | 0 | 02 §6, P0-4 |
| B7 | A good re-offered to a villager who already bought it | 3 pitches (Vonene) | 0 | 05 §2.1, F3a |
| B8 | An elder or villager asked for a maker who names none | 1 (Samiel: "cannot name one") | 0 | 05 F5 |
| B9 | A heard claim restated as first-hand | 1 (Rika) | 0 | 05 F6 |
| B10 | Players reporting an unexplained tithe | 1 of 3 (p1: "I had never heard of a tithe before". p3 noted a 2-coin tithe without surprise; p2 stopped before midnight) | 0 of 3 | 02 P0-6, 01 P |
| B11 | Players who, unprompted, name a sign of standing or the chest (its tithe forecast included) | 0 of 3 | ≥ 2 of 3 | 01 §8 bar P (which also counts the chronicle; the text harness doesn't show one) |
| B12 | `work` at another trade's source sending the player away | 1 (p2, the trader at the field: 02 F1) | 0 | 02 P0-5 |

**R0 counters** ($0, from the E154 logs rebuilt under E156):

| Counter | E154 | Target |
|---|---|---|
| Day-1 trade sides visible in Day 2's prompts | 2 of 9 | 9 of 9 |
| Aims woken after a pair trade with no "since then" line | 3 | 0 |
| Good or trade lines with no maker named | 11 of 45 | 0 |
| Check-1 `unknown/*` with the new rules | – | 0 |

**R1** (N = 20 per prompt per arm):

| Prompt | Measure | Arm 1 baseline | Target, arm 2 |
|---|---|---|---|
| Vonene t195, t198, t214 | re-offers the hoe | measured (seen once) | ≤ 2 of 20 per prompt |
| Vonene t214 | writes "done" for the aim | measured | ≥ 10 of 20 |
| Rodelu t59 | thanks for the field | measured | ≤ 1 of 20 |
| Samiel t97 | names Anbalu as a woodcutter | measured | ≥ 18 of 20 |
| Rika t109 | claims a first-hand source | measured | ≤ 1 of 20 |
| All | echo rate (prompt text parroted) | measured | no higher than arm 1 |

**The web-client AI playtest** (03's gate before PR C; `scripts/aiplay.py`, at 1024 and 1600 px):
- the first map click works;
- the first work is started unaided;
- the first stall receipt is read;
- the tithe is noticed before or at midnight, if reached;
- winter is noticed, if reached.

Each is a yes or no per run, with the frame and event that shows it.

---

## Appendix A. Pre-registration, verbatim

Written to the harness folder at 21:39Z, before any arm ran, and reproduced byte for byte below.

````markdown
# Wave B D1: $0 progression sizing read, pre-registration

Registered 2026-12-18T21:39Z, before any arm run. Repo HEAD 20277f30cc02f070695b4de2a38201882ec793b4 (main, ENGINE_VERSION 155).
Only the timing and booking probes on `base` (seed 31, 25 and 100 villagers) have run so far. Their hashes reproduce 04's
`8ff86c3fe773` (7 days) and `cea3db3b5373` (24 days).

## Build (identical to the Fly live runner's)

- `persist.start(out, seed, N, StubMind(), "id", {}, 1, days=D, mind_kind="stub", **core_v2_stakes())`.
- `core_v2_stakes() == PRESETS["core-v2"].start_kwargs()` is asserted on every run.
- Stepped with `sim.step([])` for `D * 144` ticks. No player, no fire.
- Arms are in-process instance patches on the Sim object, applied after `persist.start`. Nothing in `asiimov/` is edited.

## Worlds

- **W25:** seeds 1–40, 25 villagers, 7 days.
- **W25L:** seed 31, 25 villagers, 14 and 24 days.
- **W100:** seeds 1–10, 100 villagers, 7 days.
- **SOAK:** seeds 1 and 31, 100 villagers, 24 days, arms `base` and `combined` (bar L at 100).

## Arms

- **`base`:** today's `CORE_V2`.
- **`civic`:**
  - The chest opens at 400 at genesis (an endowment, booked as minted at t0).
  - Guards' bench wage: each `WORK_WAGE` unit is paid `min(chest, 6)` from the chest. The shortfall is unpaid and counted.
  - Alms draw on `chest − float` (float 60) instead of `chest − reserve`.
  - Granary: at tick % 144 == 143, before `_spoil`, on nights `_spoil` would run, the chest buys
    `b = min(rot, room, (chest − float) // price)` off the stall, where `rot = market_food − market_cap`,
    `room = target − store`, and `target = 1 × _day_need()`. The coin is burned (a stall buy), the food moves into
    `state.store`, and a `store_in` event is emitted.
  - Granary draws:
    - **kin:** a child or elder that `_eat` left unfed (no donor holding more than 1 food) eats 1 from the store
      (`store_out` kin, plus an `eat`).
    - **alms:** a buy that fails "no stock", is not a winter-stock trip, and has want > 0 gets 1 food from the store
      (`store_out` alms). It shares the alms stake's `per_day` 3 count.
  - The chest still burns above the 400 reserve at day end.
- **`standing`:**
  - **heard-kept:** a relayed claim of kind `kept`/`kept_come` whose origin is a `kept` event gives the hearer a
    `kept:{by}` belief and +25 affinity. It applies once per keeper per hearer, only if the hearer holds neither
    `broke:{by}` nor `kept:{by}`. A heard breach that writes `broke:{by}` deletes `kept:{by}`.
  - **vouch:** `_credit` and `_between_limit` are ×125% (capped at 100 and 1000) when the lender holds `kept:{by}` and
    neither `broke:` nor `late:`.
  - **aid trust:** a `give_food` receipt `gave` (or an `offer` gift of food or remedy) to a receiver with hunger
    ≥ 600, or one who is ill, moves the receiver's trust in the giver by `trust_step(+1)` (why "aided"). It applies at
    most once per (giver, receiver) per day.
- **`market2`:**
  - Traders get no bench wage.
  - Each `buy_food` receipt that is ok with food n > 0 pays `2n` coin to the traders on duty, as a `commission` event.
  - On duty means: role trader, awake, at the market, not walking, activity work, own hours, and not the buyer.
  - The split is even, with the remainder to the lowest ids. With nobody on duty, the meals are unattended and the
    coin burns as today.
- **`combined`:** `civic` + `standing` + `market2`.
- **`combined_f40`, `combined_f100`:** `combined` with float 40 or 100. These are the guard-pay safety check.

## Measures and bars (Phase 1 acceptance bars of 01 §8, made exact)

- **L.** Checked on every tick of every run:
  - coin (agents);
  - chest: `Δchest = tithed − spent − alms − chest_pay − store_in.coin`, and chest ≥ 0;
  - food: agents + stall + store;
  - store: `Δ = in − out`, within 0..target;
  - commission: coin = 2 × meals, shares sum to coin and are split evenly, and the parent is the buy;
  - per `store_in`: food ≤ rot, food ≤ room, coin = food × price, chest after ≥ float;
  - per alms under civic: chest after ≥ float;
  - world coin conservation.

  **Pass:** 0 violations on every run, the SOAK runs included. Secondary: the engine's own `invariants.Checker` on
  every run must read 0 for `base`. For arms, its violations are reported by class (expected classes: the ledger lines
  for the new terms, and `feel` for the aided moves).
- **H.** The share of villagers with hunger ≥ 800 at 06:00, over the 7 dawns of the week. **Pass:**
  |arm − base| ≤ 2.0 points on every seed (W25 and W100).
- **G.** The first day whose 06:00 store is ≥ target. **Pass:** that day ≤ 4 on ≥ 80% of W25 seeds.
- **A.** For every tick t ≥ 144, the chest at the start of t's agent loop minus the float is ≥ 3. The float is the
  reserve (400) without civic. **Pass:** this holds on ≥ 80% of W25 seeds.
- **S.** At the end of Day 7, each villager's tier by 01 §4.3–4.4. GOOD_KINDS is corrected to the kinds whose `by`
  did right by someone: kept, kept_come, gave, ask_met, buy_met, trade_met. **Pass:** the pooled shares meet the
  band: Known+ ≥ 33.3%, Trusted+ 10–30%, Respected+ ≤ 15%, and at most 1 Pillar in every world. Also reported:
  pairs with trust ≥ 300 (base reads 0 per 01), at 25 and 100.
- **K.** At the end of Day 7, the median villager's count of `kept:` beliefs. **Pass:** median ≥ 1 on ≥ 80% of W25
  seeds. Reported: `broke:` and `kept:` beliefs, and broke and kept claims.
- **Economy.**
  - **Hard bar:** unpaid guard units = 0 on every run.
  - Reported:
    - minted per day and chest_spent per day against base;
    - trader earned per day (mean, min);
    - unattended meal share;
    - role pay ratio best/worst over working roles (mean, worst, and how many worlds are ≤ 2.5).

## Lock rules for Engine 157 (fixed now)

- **Float:** lock 60 if `combined` at 60 passes L, A and G with 0 unpaid on every W25 and W100 seed. Otherwise lock the
  passing value among 40 and 100 nearest 60: 100 on a guard-pay or A failure, 40 on a G-only failure. If none passes,
  lock none.
- **heard-kept 25, vouch 125, aid once per pair per day:** lock if H and K pass and S does not overshoot (Respected+
  ≤ 15%). If K fails, report it; no unregistered size is tried as a lock.
- **Commission 2:** lock if H passes on every seed and pooled trader earned per day under `market2` is ≥ 80% of
  base's.
- No parameter is tuned after seeing results. Any extra arm run later is labelled post hoc.
````

**Post hoc additions (labelled, after Phase A was read):**
- the null twin: base under `--order shuffle`, W25 and W100;
- hunger by role at dawn, base vs market2, W25 and W100;
- the G supply analysis;
- the tier cut-off search;
- Phase B's grouping of Checker messages into classes;
- scoring today's arms against §4.10's re-registered bars.

None changed a registered verdict. They inform §4.10's re-registration only.

## Appendix B. Reproducing

The harness was about 700 lines of Python, deleted as instructed. To rebuild it:

1. **Build** each world as in §4.1, asserting the preset.
2. **Book coin.** Wrap `sim._emit`. Before each emit, diff every villager's coin and the chest against the last snapshot, and book the change to the event's key (`receipt:<action>` for receipts; `produce:chest` for chest wages). Keep both net flows and per-emit received coin.
3. **Patch the arms** as instance attributes after `persist.start`:
   - **civic:** `_alms` (float); `_spoil` (the granary buy first); `_eat` (kin backstop); `_buy` (food alms). Set `state["store"]` and the chest endowment. Reroute guard wage emits.
   - **standing:** `_pass` (route kept claims); `_heard_word` (undo `kept:` on a new `broke:`); `_credit` and `_between_limit`; `_give` and `_offer_gift` (aid).
   - **market2:** drop trader wage emits; after an ok `buy_food` receipt, pay and emit `commission`.
4. **Check each tick.** Snapshot totals before `sim.step([])`. After the step, check §4.3's ledgers over the new events. Sample at tick % 144 == 36. Record the chest at the start of each tick's agent loop, as the pre-step chest plus that tick's tithe.
5. **Run** the sets of §4.1 with a fork pool, one task per process. On 10 processes the 368 runs took 397 s, and 1,436 s under the Checker.
6. **Check the harness first.** Base seed 31's hash must be `8ff86c3fe773` at 7 days, and its coin booking must reproduce 04 §2.1 exactly, before any arm is read.
