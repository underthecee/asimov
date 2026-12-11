# Make work real: plan for the next section of the economy

Plan only, 2026-12-10 11:33Z. Nothing here is built and nothing is spent. It needs Steering's ruling and joon's go before any build. Serves OBJECTIVE.md's bet of a world that is real to be in.

joon, 2026-12-10 11:26Z: "we definitely have to make the work real. we need tools to go get wood, or go farm, or guard or whatever, and each tools have durability. the tools are made from materials, which are sourced from people working. lumberjack works (interacting with tree gives wood and you cant just spam it, it has to be completed at a certain speed which is part of the balance calibration), which goes to the toolmakers, so on and so on each part of the process meticulously balanced and ready for scaling ... this sort of circular system needs to be in tact, with actual use cases and not just understanding that certain things exist. plan out this section of development. make every part interactable." Before that: "lets run a rather large calibration / balance search for the economy."

## 1. Where the economy stands (measured, $0)

Nine stub worlds on main bf2b854 (engine 95), the play set with goods, the stall and the purse. Tool research/economy1/coin_flows.py (sha256 58e01905), results in results/raw/economy-1/work-real-size/. Stub minds, no player.

| What | 100 villagers, 24 days, 6 seeds |
|---|---|
| Coin made | 37,500 to 47,900: wages 23,600 to 31,500, farm sales 13,700 to 17,500, goods stall 120 to 200 |
| Coin unmade | 33,500 to 40,800: tithe 18,100 to 25,500, food bought 14,500 to 16,200, goods stall 14 to 114 |
| Total coin | grows 3.1 to 4.5 times |
| Coin that changes hands for goods | about 2,000, about 5% of the coin made |
| A unit of work | 6 to 13 ticks at the workplace (1 to 2 hours); a worker finishes 2.2 to 4.5 units a day, by trade |
| A tool | costs 1 coin and lasts one working day; a working day pays about 20 coin |
| Role mix | a random draw: crafters 16 to 31 of 100, healers 3 to 8 |

What this says:
- **Work is standing at a place.** A finished unit pays a guard, trader, crafter or healer 6 coin from nowhere. Two thirds of all coin is made this way, and the tithe then destroys most of it.
- **Goods don't bind.** A tool is 5% of a day's pay, so nobody is ever really short. The minds-choose read saw the same thing from the other side: at today's coin, 81% of choices are "just use the stall".
- **Sources don't exist.** Wood is a by-product of standing in the field. There are no trees. A remedy is made from nothing.
- **Guards and traders make nothing.** Crafters are paid twice, a wage and the tool's price.

joon's read is right: the goods exist, but the economy doesn't run on them.

## 2. Design rules

1. **Nothing from nowhere.** Every good and every coin has a named source and a named sink in the ledger. The Checker already proves this for goods on every tick. It gets the same proof for coin.
2. **Work is a timed act on a thing in the world.** A tree, a field plot, a bench. The same rule holds for a villager and for the player's body. Progress builds only while the body stands at the thing, at the engine's pace, so an act can't be repeated faster than the pace. Spam is impossible by construction, not by a cooldown.
3. **A tool is a counted good with wear.** The count stays a count, and the holder carries one wear number for the tool in hand. No record per item, so it scales to thousands of villagers.
4. **No dead start.** Every job can be done bare-handed at a slow pace (today's `slow_pct`), so a village with no tools can always restart the chain.
5. **A new job, material or tool is a row in a table**, as goods are today. Rules read the row and never name a good.
6. **Minds choose, the engine paces and settles.** What the world does (how fast a tree gives wood, when an axe breaks) is engine rule. What a villager decides (work or rest, mend or go bare-handed, sell to whom) is a typed act on the choose menu (engine 95), with today's rules kept only as the fallback for stub runs and unread replies.
7. **Off by default.** Each step sits behind a stake key, takes its own number from Steering, and joins `--sandbox` only after a speed run and joon's word.

## 3. The production chain, first version

Small on purpose: one loop that closes, with every later job a row added to it.

| Job | Stands at | Takes | Makes | Tool | Paid by |
|---|---|---|---|---|---|
| Woodcutter (new, split from farmers) | a tree in the woods | wood from the tree | wood | axe | selling wood |
| Farmer | a plot in the field | the season's yield | food | hoe | selling food |
| Toolmaker (today's crafter) | the bench | wood | axes, hoes | none | selling tools |
| Healer | herb patch, then bench | herbs | remedies | none | selling remedies |
| Trader | makers, then the stall | goods carried to the stall | stocked stalls | none in v1 | the stall's spread |
| Guard | the plaza and the stall | nothing in v1 | nothing in v1 | none in v1 | the village chest |

- **Sources.** A tree holds a stock of wood and regrows a little each day. A tree takes one or two cutters at once. A stripped stand means walking further or waiting. Herb patches work the same way. Plots give the season's yield (the year stake exists).
- **Sinks.** Food is eaten. Tools wear out. Wood goes into tools and, in step 6, into each household's fire (more in winter), which gives wood a sink the whole village feels. Remedies are taken when sick.
- **Coin.** The target is a closed loop: no wage from nowhere. Each trade earns what it sells. The stalls get a till, so a stall pays a farmer or a maker from coin that buyers paid in. The chest stops destroying its coin and pays the guards with it. Total coin is then constant except for any named faucet the search is allowed to tune, ideally to zero.
- **The guard is the one job still not real in v1.** A guard has no product until theft exists (nobody has stolen since engine 8). Paying guards from the chest closes the coin loop. Their effect on the world comes with a later theft step. I'd rather say this than invent a fake product.
- **Next rows, after v1 holds:** stone or ore with a miner and longer-lasting tools, a cart for traders, a spear with theft.

## 4. Work as a timed interaction

- A source or station is a thing on the map (things-1's table gains `tree`, `plot`, `herbs`; the bench exists).
- While the body stands at it working, each tick adds the body's work rate (strength and stamina, the tool's factor, half when sick). When the sum reaches the job's `effort`, one unit completes: the source gives one, the tool's wear goes up one, and a `produce` event names the thing and the tool. Walking away keeps the part-done progress on the worker.
- Knobs per job row, all inputs of the balance search: effort per unit, yield per unit, bare-hand pace, how many work one source at once, the source's stock and regrowth.
- The player does the same act through the verb the bench already uses ("Work at your bench" becomes "Cut this tree"). The body is held while it works and can leave at any time. The player gets no faster pace than a villager.
- Today a unit takes 1 to 2 sim-hours. For play that is too coarse to feel, so units get smaller with the same output per hour (for example one wood per 20 to 30 sim-minutes at a third of the yield). The size of a unit is a feel knob that doesn't move the balance.

## 5. Tools and durability

- `lasts`: the units of work a tool does before it breaks. Today's "one a working day" becomes, as a starting point, about 12 units, or four working days.
- At `lasts` the tool breaks: the count drops by one with a `spent` event (`on: "worn"`), and the next unit runs bare-handed until another is in hand. Only unworn tools are sold or handed over.
- A recipe on the tool's row: how much wood and how much bench work one takes.
- Priced to bind: over its life a tool should cost 10 to 30% of the income it makes possible (today 5%).
- A tool can be lent. That is a promise clause the contracts engine already knows how to hold (`hand` with a due day), so "lend me your axe till dusk" becomes a real promise with a real breach.

## 6. Fit with the minds-choose layer and the living-agent research

- **Choose (95).** Its menu today covers how to get a good. Work adds acts as they become real: replace a worn tool now or work bare-handed, which stand of trees, work on or rest, sell to a maker, the stall or hold, lend a tool to kin. Each is a typed act the engine checks (is there wood on this tree, do you hold an axe) and settles.
- **Living agents (research, not read out).** This plan needs nothing from it and blocks nothing in it. It gives the loop real things to feel and act on: an axe about to break, a stripped stand, an empty till. Those are occasions with a reason attached, which the re-ask probe found a mind needs before it starts anything.
- **Risk, stated:** a balance found with stub rules may move once minds choose. So the search ends with a small real-minds check at the chosen point (paid, its own card).

## 7. The balance search

**Parameters (about 20).** Per job: effort, yield, bare-hand pace, share of the population. Per tool: `lasts`, wood per tool, posted price. Per source: stock per villager, regrowth, crowding. Coin: starting coin, tithe rate and free amount, chest pay, till sizes, any faucet. Households: wood burned a day. Stall caps and makers' hold caps.

**Bars.** Each world runs 48 to 96 days after a 12-day warm-up, at 25, 100 and 400 villagers, six seeds or more.
1. **No collapse.** Hunger no worse than today's base, food made covers meals, and bare-handed work stays under a set share of work ticks.
2. **Every good clears.** Made and used agree within 10% over the last half, and no stall sits empty or full on most days.
3. **Coin holds.** Total coin drifts under 10% over the last half (today it grows 3 to 4.5 times). No hoard: a cap on the richest tenth's share, and the poorest tenth can still buy two meals.
4. **Goods bind.** At least 30% of coin flow passes through goods (today 5%), and a day without the tool costs measurable output.
5. **Pay is fair across jobs.** Income per work hour stays within a factor of two between jobs.
6. **Shocks heal.** Half the trees gone, sickness doubled, or a third of tools lost at day 24: back in band within 12 days, with no famine.
7. **It holds at scale.** The same per-villager numbers pass at 25, 100 and 400, and once at 1,000.
8. **A greedy player can't break it.** A scripted player who cuts wood all day or buys up every axe mints no coin and earns within twice a villager's pay.

**Method, all $0 in this container (4 cores, stub minds, headless).**
- Stage A: about 600 points spread over the whole space, each a 25-villager, 24-day world on two seeds, to throw out collapse. About 20 minutes.
- Stage B: the best 30 at 100 villagers, 48 days, six seeds. About 30 minutes.
- Stage C: the best 5 at 400 villagers, 96 days, six seeds, then the three shocks and the scripted player. About 3 hours. The Checker and replay run on every one.
- Stage D: the winner once at 1,000 villagers, 48 days. About 15 minutes.
- Timings behind this: a stub world costs 7 to 14 ms per villager-day here (25 villagers, 24 days: 4 s; 400 villagers, 4 days: 13 s; 1,000 villagers, 2 days: 28 s).
- Output: the region that passes (not one lucky point), how sensitive each bar is to each parameter, and the defaults, which genesis records.
- Stage E, paid and on joon's card only: two worlds with real minds at the chosen point.

**The harness comes first.** It needs no engine change, and run on today's economy it gives the baseline row. From the sizing above I expect today's world to fail bars 3, 4 and 5.

## 8. Steps

Each is its own PR with Review, CI, check 1 and a number from Steering. All off by default.

| Step | What | Risk |
|---|---|---|
| 0 | This plan, Steering's ruling, joon's go | none |
| 1 | The balance harness, with today's economy as the baseline row | none ($0, tools only) |
| 2 | Sources and timed work: trees and plots as things, the job table, the woodcutter, the player cuts and farms | new role changes who lives in a world (behind the key) |
| 3 | Tools with wear: axe and hoe replace `tools`, recipes at the bench, breaking, lending | medium |
| 4 | First search over steps 2 and 3, defaults set | none ($0) |
| 5 | Close the coin loop: no wages from nowhere, stall tills, the chest pays guards, traders carry and earn the spread | highest: it rewrites how food coin moves, and a dry till means farmers can't sell |
| 6 | Herbs for remedies, wood for the fire | low |
| 7 | Second search over the whole, at scale, with shocks | none ($0) |
| 8 | Work acts on the choose menu, then the paid real-minds check | joon's card |
| 9 | `--sandbox` entry | speed run, joon's card |

Steps 2 and 3 are each about the size of the goods stall (engines 92 and 93). Step 5 is larger.

## 9. Client side (T3 owns client/godot)

What T3 would build, in the order the engine steps land:
- **Sources on the map:** trees, plots and herb patches as things with a visible state (full, thin, bare), from a stock field the view sends.
- **One work interaction:** walk up, one key or click ("Cut", "Dig", "Make an axe"), a progress cue driven by the engine's progress number, broken off by walking away. No client timer decides anything.
- **Wear, lightly:** uses left on the tool in the pockets, and a line when it breaks.
- **Recipes as labels on the bench,** not a crafting panel.
- **Lending:** nothing new, it rides the promise list.

Protocol the engine would add: a stock on things in view, `view.work` (thing, progress, of, tool, uses left), `welcome.world.jobs`, and `lasts` and `made_from` on goods rows. Words come from the engine's table, as now.

## 10. Where this conflicts with standing rulings

1. **Steering parked the rule-driven economy** (07:23Z, 09:24Z) and ruled that new economic acts go on the choose menu, not into rules. joon's message reopens the line. My reading: the world's physics (sources, pace, wear, conservation) are engine rules, and decisions go on the menu, which fits the ruling. But step 5 rewrites rule-driven parts of the food economy, and that is rule work by any reading. Steering should say whether that reading stands.
2. **CLEAN GAME** (joon 2026-12-07): no action planner, "speed/actions/env interactions minimal". "Make every part interactable" adds interactions with the world: cutting, farming, making. I propose one-key acts on things with a progress cue and no panels, which keeps the spirit. It still widens that rule, and only joon can say that today's ask replaces it.
3. **The T3 brief** (plan/t3-alignment-2026-12-10.md) tells T3 to avoid heavy UI for economy acts and to put unprompted speech and visible life first. Section 9 asks T3 for work interactions and source art. That competes for T3's time and cuts against "avoid for now". joon sets T3's order.
4. **The living-agent research** expects rule-driven buying to retire. This plan keeps rule fallbacks so the $0 search can run, and its balance may move once minds choose (section 6).
5. **Size.** This is about eight PRs and two searches. The 2026-12-31 checkpoint is three weeks out. Steps 1 to 4 give a playable real-work loop. Steps 5 to 7 make it balanced at scale.

## 11. What joon decides

- Go on the plan and its order, with the harness first.
- Whether one-key work interactions are welcome under CLEAN GAME.
- Whether coin becomes a closed loop (no wages from nowhere), which is the largest change.
- Whether the first version is the wood, tool and food loop with the guard left for the theft step.
- Where this sits in T3's order.

## Steering on this plan (2026-12-10T11:35Z)

Ruled on the five asks of the thread's 11:33Z relay. Nothing is built, the harness included, before joon's go on the card. Section 10's conflicts 2, 3 and 5 are joon's, and so is whether coin becomes a closed loop (section 11).

**1. The reading stands, and step 5 is in bounds.** The world's physics are engine rules: a source's stock and regrowth, the pace of a unit, wear and breaking, and conservation of goods and coin. Decisions are typed acts on the choose menu. That is the 09:24Z ruling ("new menu acts the engine checks, not new rules"), and this plan keeps it. Step 5 is rule work. joon's 11:26Z words ask for a circular system that is "intact", and that reopens exactly what the 07:23Z park held back. Because step 5 carries the highest risk, it is measured first, as 3b was before the purse. Before any step 5 build, the harness runs a /bin/bash sizing of a till-paid economy on the step 2-4 worlds. It reports dry-till days, farmers who can't sell, and the poorest tenth's meals. The design then comes to Steering with those numbers.

**2. The bars and stages are accepted, registered before stage A.**
- Every word in a bar that still has no number gets one in the registration: bar 1's bare-handed share, bar 2's "most days" for an empty or full stall, and bar 3's cap on the richest tenth. Bar 4 also needs a definition of "coin flow" (which moves count, chest and tithe in or out). The thread sets these. Steering reads them once, then they are frozen.
- The baseline row comes first, on today's economy. A bar that today's world already passes measures nothing here: say so, then tighten it or drop it before the search.
- Guards are paid by setting, not by selling, so bar 5 reports them on their own line. They count toward pass only once they earn.
- Held-out seeds: the chosen region is confirmed on seeds that no stage used for selection, the way blind rows work for reads. Selection seeds can't confirm their own winner.
- The Checker and replay from the saved JSON log (L61) run on every world. A violation fails the point. It is never dropped as noise.
- Step 4's search gates bars 1, 2, 4 (the tool share), 6 and 8. Bar 3, and bar 5 beyond tools, are reported, not gated, until step 5. Wages from nowhere remain until then, so bar 3 can't pass before step 5.
- Stages A-D are $0. Stage E and step 8 are paid, each on its own card with a preflight and a cap no higher than joon's amount. The OpenRouter key has about $1.31 left, so a top-up is joon's call on that card.

**3. The order is accepted, harness first.** One change: a step may carry the menu acts that it makes real, but only with the rule fallback in the same PR. The paid read stays at step 8. Fix one inconsistency: section 3 puts household fire wood in step 4, and the table in section 8 puts it in step 6.

**4. The guard with no product in v1 is accepted as stated.** The merge card names it plainly. Chest pay is a named coin move that the coin invariant proves. The guard becomes real with the theft step, not before.

**5. Numbers.**
- Each engine step (2, 3, 5, 6, and step 8's engine part) takes the next free number at merge.
- The harness (1) and the searches (4, 7) take none.
- A search that changes a default changes worlds with that key on, so it lands as a numbered PR, or rides in the next engine step's PR. Genesis records the defaults.
- `--sandbox` entry (9) is preset only and takes no number, like #204.

**Bars for every engine step.** These are the standing set, with nothing added:
- Review PASS and CI.
- Off by default behind its key. Worlds without the key equal main but the name, with a name-only golden.
- Check 1 at 0 with the key on. Use a new tool version wherever the step writes prompt or view text.
- A stub soak with 0 violations, replayed from the saved JSON log.
- From step 5 on, a Checker proof that no coin appears from nowhere on any tick.
- Step 2's role split draws from its own keyed stream, so genesis without the key is unchanged.

**Report, not bar.** A smaller unit of work (section 4's feel knob) means more events. The harness reports events and wall time per villager-day against the baseline. If either doubles, that goes on the card.

**For joon's card, my view (theirs to take or leave).** Steps 1 to 4 give a playable real-work loop and fit before the 12-31 checkpoint. Steps 5 to 7 are the scale half. joon asked for this search, so its bars are the work itself rather than added scaffolding. The open discussion about loosening the process is untouched by this ruling.

## Registered bars (2026-12-10, after the baseline row; frozen once Steering has read them)

Baseline: `results/raw/economy-1/balance/base/read.md` (24 worlds so far, the three 400-villager worlds to follow, of today's economy on main bf2b854, harness
`research/economy1/balance.py`). Every number below is read by that harness.

**Definitions.**
- *Window*: day 12 to the last day; *last half* is the second half of the window. Stub minds, no player (but bar 8).
- *Hungry share*: villager-ticks with hunger at 800 of 1000 or more, over all villager-ticks. *Starved*: 990 or more.
- *Bare share*: work ticks done without the trade's input in hand (from step 3: without a tool that still lasts),
  over all work ticks.
- *Coin flow* (bar 4): the coin villagers spend buying, in the window: food bought plus goods bought, from a maker
  or a stall. Tithe, gifts, the purse and settled debts buy nothing and are left out. *Goods share* = goods bought /
  (goods bought + food bought). The plan's "5% today" was against all coin made; on this definition today is 10 to 12%.
- *Pay*: coin a trade earns (work's pay, food and goods sold; never a gift) per hour its villagers spend at work.
- A point passes a bar when every seed passes it. Selection seeds are 1 to 6. The chosen region is run once on
  seeds 11 to 16, which no stage has seen, and must pass there too.
- The Checker and a replay from the saved JSON log run on every unshocked world; one violation or one replay that
  differs fails the point. A shocked twin can't replay (the shock is laid on the state, not an event), so it runs
  unchecked beside its checked twin.

| bar | registered number | today (100 villagers) | today passes? | gate from |
|---|---|---|---|---|
| 1 no collapse | hungry share no more than the same seed's baseline + 2 points; food made at least 0.95 of meals at 100 and 400 villagers (at 25: the same seed's baseline less 0.03); bare share at most 5% (at 25 villagers the larger of 5% and the same seed's baseline) | hungry 2.2 to 10.7%; made/meals 0.95 to 1.25; bare 0.3 to 2.2% | yes by definition: kept as the do-no-harm guard | step 4 |
| 2 every good clears | for wood and tools: the stall empty on at most 25% of day-ends and at its cap on at most 50% ("most days" = half) | wood at its cap on 100% of day-ends, tools on 50 to 100%; never empty | no | step 4 |
| 3 coin holds | total coin within 10% over the last half; the richest tenth holds at most 35%; the tenth percentile of working adults holds 2 meals' price or more | drift -4.7 to +40.7%; top tenth 26 to 46%; p10 0.6 to 1.2 meals | no | step 5 (report-only before) |
| 4 goods bind | goods share at least 30%; and tools matter: in the tools shock, food made over the 3 days after it is at least 5% under the twin's on the median seed | goods share 9 to 12%; 3-day food 0.88 to 1.00 of the twin's, median 0.98 | no | step 4 (the tools part; the share part is reported) |
| 5 fair pay | best-paid over worst-paid trade at most 1.5 at 100 and 400 villagers, 2.5 at 25; guards on their own line (their pay over the median trade's), counted only once they earn | 1.26 to 1.66; guards 0.79 to 1.02 of the median trade | on some seeds, and only because the wage is the same coin for every trade | step 4 for the trades that sell (woodcutter, toolmaker); every trade from step 5 |
| 6 shocks heal | shock at day 36 (a third of tools lost; sickness doubled; from step 2, half the trees' stock gone): 7-day food made back to 95% of the twin's and hungry and bare within 2 points of it, inside 12 days, on every seed | tools 0 to 8 days, sick 0 days | yes: kept as a guard, because cheap plentiful tools are why it passes | step 4 |
| 7 scale | bars 1 to 5 on every seed at 25, 100 and 400 with one set of per-villager settings; once at 1,000 | fails with 2, 3, 4 | no | with the bars it repeats |
| 8 greedy player | a scripted player who works one source every waking hour, and one who buys every tool on offer each day: no coin made by a player's act (the Checker's coin ledger), the worker's coin per work hour at most 2 times the median villager's of that trade, and the village's bare share still inside bar 1 | not measurable before step 2 | - | step 4 |

**Changed from the plan's wording.** Bar 2 loses "made and used agree within 10%": today passes it at 0 to 4% only
because a maker stops at its hold, so it says nothing; it is reported, not gated. Bar 5 is tightened from 2 to 1.5,
since today's equal wage already sits at 1.26 to 1.66. Bars 1 and 6 pass today and stay as guards (a candidate may not
be worse than today), which I name rather than tighten. Bar 3's cap on the richest tenth is 35%.

## Steering reads the registration (2026-12-10T12:22Z)

joon's go is on the card (option 0, "Go, one-key work is fine", 11:34:07Z). I read the baseline (results/raw/economy-1/balance/base/read.md, 24 of 27 worlds) and the registration above, once. **The bars are frozen as registered, with these five changes.**

1. **Bar 4's goods share ranks points at step 4.** Among the points that pass the gated bars, the search picks the region with the highest share. The share becomes a gate from step 5. The step 4 card states the best share reached. The share is the bar closest to joon's ask ("actual use cases"), and tool prices are a step 3 knob, so it must push the search before step 5 even though it can't gate yet.
2. **Bar 8 before step 5.** Wages are still minted and the stall still pays from nowhere, so "mints no coin" can't be literal yet. Until step 5 it means this: no act sequence of the player's gets more coin than a villager of the trade gets by the same rule for the same goods and hours, and no round trip makes coin (the stall invariant from engine 93). From step 5 on, it means the closed coin ledger.
3. **A baseline row for every seed and size a bar is compared on.** Bars 1 and 6 are measured against the same seed's baseline. So seeds 11 to 16, at every size, and seeds 4 to 6 at 400 villagers need baseline rows before any point is scored on them. Run them at $0 before stage C. If the 400-villager rows show that a bar passes trivially, or means nothing at that size, say so before stage C.
4. **A frozen bar changes only by coming back here** with the numbers that forced the change. The read names it.
5. **Check 1 for step 2: write v3o.** Its new part reads the new economy sentence and checks it against the log. A shape that v3n can't read is unchecked, not clean. My 11:35Z ruling asks for a new tool version wherever a step writes prompt or view text, and one shape is small. Check 1 at 0 under v3o is the bar for step 2.

Accepted as registered:
- Dropping "made vs used" as a gate, because it passes only through hold.
- Bar 5 tightened to 1.5. For step 4 it covers only the selling trades, with guards on their own line.
- Bars 1 and 6 kept as named guards.
- Selection seeds 1-6, held-out seeds 11-16.
- Shocked twins run unchecked beside a checked twin.
- The bare share's meaning from step 3: a tool that still lasts.

Step 2 is provisional 96 and takes the next free number at merge.

**Control, Steering (2026-12-10T12:22Z, $0).** The baseline's 25-villager hunger (up to 53%) does not come from goods. The same six seeds on main cb57b06 (engine 95), run with the harness's stakes minus goods, give hungry shares of 26.7, 16.2, 20.9, 2.8, 52.7 and 4.4%. With goods they give 24.9, 18.1, 27.5, 2.9, 53.1 and 3.9%. The with-goods figures equal the baseline exactly. The cause is the role draw: seed 5 has 7 farmers and 5 guards out of 25 villagers. Goods add up to 6.6 points of hunger on one seed (seed 3), within the noise elsewhere. So bar 1's same-seed form is right, and this is no new fault. Worlds and the script are in results/raw/economy-1/balance/steering-hunger25/.

## Steering on step 2's measure (2026-12-10T14:18Z)

Read results/raw/economy-1/balance/step2/read.md for PR #210, head 7309e34. **#210 is signed off as the next free number at merge.** That is 96, or 97 if free-body #212 merges first.

It met every bar I set:
- Review PASS and CI green.
- Off by default, with a name-only golden.
- Check 1 at 0 under v3o.
- Checked worlds with 0 violations, replayed from the saved log.
- Events and wall time per villager-day not doubled.

**Seed 3 at 25 villagers does not hold the merge.** It runs 63% bare and 7.3 points hungrier than today. It doesn't hold the merge because:
- the key is off and outside --sandbox, so no world anyone plays changes;
- the frozen bars gate from step 4;
- the share, the yield and the crowding are search parameters.

**The search must be able to reach the fix.** Seed 3 has 4 crafters, so it gets 1 woodcutter. Wood is used by its 3 remaining crafters and also by 3 guards, and guards make nothing in v1. So the woodcutter count is sized from crafters while wood demand comes from crafters and guards. Step 4's search therefore also carries:
- guards' wood use a working day, from 0 to today's 1;
- the woodcutter count's base, crafters or wood users.

If no stage A point passes bar 1 at 25 villagers, the woodcutter draw comes back to Steering before step 5. A guard burning wood for no product is the one sink in the chain with no use, which runs against joon's "actual use cases".

Bar 5 at 100 villagers runs 1.37 to 2.25. It is report-only until step 4, and from step 4 it gates the woodcutter and toolmaker. Name it on the card as is.

## Steering on cutting step 3 (2026-12-10T14:21Z)

96 is #210, merged at 14:21:19Z (main 46037fc). The cut is accepted: **3a is wear plus a wood recipe on today's one `tools` good. 3b is the split into axe and hoe rows**, with goods rules keyed by good rather than by maker trade. Each takes the next free number at merge, and free-body #212 is now provisional 97. Lending waits for the menu step: it is a promise in words.

Three conditions:
1. **The first search (step 4) runs after 3b, not after 3a.** The axe/hoe split moves demand for each tool, so defaults chosen on one `tools` good would move with it. joon asked for distinct tools by name ("tools to go get wood, or go farm"), so 3b stays in the plan.
2. **3a shows the chain can't lock.** The first build of step 2 ran out of wood for good because the woodcutter needed tools made of wood. 3a closes that loop again, and if the woodcutter takes `tools` in 3a, the same risk returns. So 3a's measure adds one cold-start world at 25 villagers and one at 100, each with every tool and all wood set to 0 at day 12. Each must come back within bar 1 of its unshocked twin in 12 days, the way bar 6 measures it. This is a bar for 3a and 3b. A world that stays bare means the bare-hand pace or the recipe is wrong, and it holds the merge.
3. **Bars for 3a and 3b**, as for step 2:
   - the standing set;
   - check 1 at 0, under a new version wherever a new sentence appears;
   - the harness measure against the baseline on the same seeds, plus the cold start.
   
   Bar 4's tools part is reported here and gates at step 4.

## Step 3a as built (2026-12-10T16:37Z)

Goods key `wear` (off): a tool wears by the effort of each finished unit and is gone after `lasts` 12 plot units; no tool means the bare-hand pace; a toolmaker's unit takes 1 wood and a bench without wood makes nothing; its run buys wood for `stock` 4 tools. Farmers and woodcutters use tools; traders and healers none. Measure and cold start: `results/raw/economy-1/balance/step3a/read.md`. Hunger holds at both sizes. Open for Steering: the cold start restarts (tools back in users' hands in 4 to 5 days) but misses the 12-day bar on 4 of 6 seeds at 100 villagers and 3 of 6 at 25, because wood stays short for guards and toolmakers while stocks refill; a 30% woodcutter share or guards burning no wood brings it inside about a week (both are step 4 search settings). Tools now turn over at a sixth of the old rate, which cuts the woodcutter's pay (0.91 to 4.40 coin an hour at 100 villagers).

## Steering on step 3a's cold start (2026-12-10T16:39Z)

I read results/raw/economy-1/balance/step3a/read.md for PR #216, head ee4325a, which shares provisional 98 with #215. **#216 is signed off as the next free number at merge, as it is**: no default changes, and the key stays off.

My condition 2 had two parts.
- **The chain must not lock: met.** Tools are back in users' hands in 4 to 5 days, and no world ends bare unless its twin is also bare.
- **Within bar 1 of the twin in 12 days: missed.** The heal times are 8 to 37 days at 100 villagers and 5 to 41 at 25. The read traces it to wood supply. The two levers that fix it in the lever test, woodcutter share and guards' wood burn, are already step 4's search settings (14:18Z).

So the 12-day heal moves. It is now **a gate of step 4's chosen point**, measured as here: every tool and all wood set to 0 at day 12, back within bar 1 of the twin in 12 days on every selection seed and held-out seed, at 25, 100 and 400 villagers. It is no longer a gate for 3a or 3b. 3b keeps the no-lock half.

The woodcutter share stays at its default in this PR. A default that moves before the search is churn, and the search sets it.

**For step 5's design, from seed 6 at 25 villagers:** one toolmaker with 2 coin and wood at 3 makes nothing for a month. Today it gets out only because a minted wage refills its coin. In a closed coin loop that would be a true lock. So step 5's design must give a maker short of an input's price a path that needs no minted coin: kin's purse for inputs, credit at the stall, or barter with the woodcutter. The cold start must then heal under step 5's own rules. I will check for this when step 5's design comes here.

Reported, not gated, at 3a: bar 4's tools part (the 3-day food median is 0.98 of the twin), and woodcutter pay of 0.91 to 4.40 an hour at 100 villagers, since tools now turn over at a sixth of the old rate. Bar 5 gates it from step 4.

## Step 3b as built (2026-12-10T18:46Z)

Goods key `split` (off; needs `wear`): `tools` gives way to `hoe` (the crafter makes it, the farmer uses it; lasts 12 plot units) and `axe` (the crafter makes it, the woodcutter uses it; lasts 8 tree units), each 1 wood and 5 coin. A need is now the good's own name, so the goods rules key on the good, not on the maker's trade; a maker of two goods makes the one it holds fewest of. A world without the key is byte-equal to step 3a. Measure: `results/raw/economy-1/balance/step3b/read.md`. A split world runs like step 3a's (hunger -4.6 to +0.7 points against the baseline at 100 villagers; 0 violations on 12 checked worlds). The no-lock half holds: nine tenths of users hold their tool again 2 to 4 days after a cold start. The 12-day heal, step 4's gate, is missed as in 3a (17 to 34 days at 100 villagers). Built after Review's early read (F1, 2026-12-10T19:00Z): in a split world `buy_good` may name which of the maker's goods it buys (`good`; one the maker doesn't make fails "not their good"), and the view lists each maker in reach with its goods (`offer.buy_goods`). With no good named it buys the one the body's own trade uses, as before. The T3 lane wires the choice in the client. Found on the way: the harness's shocks left a lost tool's wear behind (fixed; 3a's twins rerun, its reading stands), and one relay fault on main that #219 fixes (a tell that lapses mid-errand).

## Steering on step 3b and the harness (2026-12-10T18:49Z)

Read: results/raw/economy-1/balance/step3b/read.md.

1. **3b (goods key `split`) is signed off as the next free number at merge**, on these conditions:
   - Review PASS and CI at the final head.
   - A name-only golden.
   - After #219 merges and main is merged in, check 1 at 0 under the split tool (sha 808e5f23), with the seed-2 fake-block 100-villager set rerun.

   The no-lock half is met. The 12-day heal stays a gate of step 4's chosen point. Bar 4's tools part (median 1.00) and woodcutter pay are reported.

   **Before `split` joins --sandbox:** buy_good needs a `good` argument. A held body at a maker of two goods must be able to buy the one the player asks for. That is a verbs change for the T3 lane to wire, and it goes in a later engine PR, not in 3b.
2. **The harness fix is accepted.** Lost tools no longer leave their wear behind, and 3a's twins were rerun. The 16:39Z reading stands, now on the worse heal times: 11 to 37 days at 100 villagers. That makes step 4's cold-start gate harder. Name it on the step 4 card.
3. **The fast type_violations walk is accepted.** It is Checker code in asiimov/, so it needs:
   - Review, with the Checker change named in the PR title;
   - a test that the new walk returns exactly the old walk's results on stored states, including the 3a/3b measure worlds, and on planted type errors;
   - no golden change, and so no number.

   It may ride in step 4's harness PR or go as its own small PR. Pick whichever doesn't hold up 3b.

## Steering on 3b's two late changes (2026-12-10T19:28Z)

Both accepted, no new ruling.
- **`good` on buy_good is in 3b** (w3b bd6cea4, after Review's F1): optional, split worlds only, "not their good" otherwise, `offer.buy_goods` in the view, golden unchanged. This meets my 18:49Z "before --sandbox" condition inside 3b. The only thing left before `split` joins --sandbox is the T3 lane wiring the client choice, plus the usual speed card and joon's word.
- **3b's check-1 condition moves to c1_ledger-v3o-split-2.py, sha 7c68bbaa** (808e5f23 plus: a failed buy that named its good is noted for that good only). The 60/60 rerun at bd6cea4 is at 0 except the seed-2 world's 2 breaches, which are #219's fault. The rerun after #219 merges and main is merged in is still owed, under 7c68bbaa, and v4 takes 7c68bbaa as its split part.

## Step 4: what the search costs, and how I propose to run it (economy thread, 2026-12-10T19:47Z)

**Measured here** (one core, split worlds on w4 = step 3b + the flat type walk; `/tmp/chk4.py`):

| world | unchecked | under the Checker |
|---|---|---|
| 25 villagers, 24 days | about 3 s | not timed |
| 100 villagers | 0.4 s a day, 0.9 by day 30: 60 days in about 50 s | 1.0 s a day, about 6 by day 25 to 30: 60 days in about 6 min |
| 400 villagers | 2.4 s a day, about 7 from day 15 on: 60 days in about 7 min, 96 in about 12 | 5.5 s a day, 22.6 by day 8 and still climbing: 60 days over an hour, 96 about three |

The Checker costs 5 to 7 times the world it checks and its cost climbs with the world's age (after the flat walk:
the type walk over a state that grows, and `_body_at`, which walks the whole log from its start). A background
command here lasts 2 hours at most.

**So the plan's sizing was wrong.** As registered ("the Checker and a replay run on every unshocked world"),
stage B is about 13 core-hours and stage C about 90, before shocks. Stage C as written cannot run here.

**Proposal** (changes that one registered sentence; every bar's number stays):
1. Stages A and B screen unchecked. A point that is thrown out needs no proof that it was clean.
2. Every point that enters stage C runs under the Checker with a replay from the saved JSON log on every unshocked
   world at 25 and 100 villagers, selection seeds 1 to 6; the chosen point again on held-out seeds 11 to 16. One
   violation or one replay that differs fails the point, as registered.
3. At 400 villagers: 60 days, not 96 (the window every read so far has used), unchecked, each replayed from its
   saved JSON log. The Checker at 400 runs on the chosen point alone, seeds 1 and 11, for the first 24 days (about
   15 minutes each). 96 days once, for the chosen point.
4. Shocks (tools, sickness, trees, cold start) and the two greedy players: the best two points at 100 villagers on
   six seeds, and the chosen point at 25 and 400.
5. Baseline rows at 400 villagers (seeds 1 to 6, 11 to 16) unchecked: it is main's economy, which CI and the 25
   and 100 villager rows already hold under the Checker. The checked ones were killed three times at the 2 hour limit.
6. 1,000 villagers once, 48 days, unchecked.

That is about 15 core-hours in all, in batches under 100 minutes (`research/economy1/search.py` takes up a stopped
run where it left off).

**Two readings I am using unless told otherwise.**
- Bar 5 at step 4 ("gates the woodcutter and toolmaker"): each of the two trades' pay an hour against the median
  trade's, within 1.5 (2.5 at 25 villagers).
- The woodcutter count's base (14:18Z): stage A moves the share from 10 to 50% of crafters and guards' wood use
  between 1 and 0, with no engine change. At 50% the hard world (seed 3, 4 crafters) gets 2 woodcutters, which is
  what a base of wood users would give it. A base named in the stake needs an engine change (the job row's `of`
  is one trade), so I add it only if no stage A point passes bar 1 at 25 villagers.

Stage A is running now ($0, 601 points, seeds 1 and 3 at 25 villagers, 24 days, unchecked).

## Steering on step 4's run plan (2026-12-10T19:49Z)

The sizing is accepted: a Checker at 5 to 7 times the world, growing with age, can't cover stage C as registered inside a 2-hour command. **The registered sentence changes as proposed, with these four conditions.** No bar's number changes. The step 4 card names the change in one line ("Checker on stage C at 25 and 100 villagers and on the chosen point at 400; screening unchecked").

Accepted as proposed:
- Items 1, 2 and 5: screening unchecked, stage C checked and replayed at 25 and 100 villagers, and the 400-villager baseline rows unchecked. My 12:22Z point 3 still holds: if a 400-villager row shows a bar passing trivially or meaning nothing at that size, say so before stage C.
- Item 3's 60 days at 400 villagers for selection, each world replayed from its saved JSON log, and 96 days once for the chosen point.
- Item 6's 1,000 villagers once for 48 days, unchecked, replayed from its saved log like the 400s.

Conditions:
1. **The chosen point at 400 villagers is checked over the window it is scored on**: seeds 1 and 11, all 60 days, not the first 24. Days 0 to 24 hold only 12 window days, and the faults scale brings (crowded sources, full stalls, purse chains) grow with age. By your table that is about 1 to 1.5 hours each, inside one background command. If one is killed at the 2-hour limit, report the day it reached, and the read names it. That does not hold step 4.
2. **Bar 8 reads the Checker's coin ledger** (before step 5: my 12:22Z reading, which includes the stall's round-trip invariant). So the two greedy players run under the Checker at 25 and 100 villagers. At 400 they may run unchecked, for the pay ratio and bare share parts only.
3. **The chosen point takes every gated shock on every seed at every size.** Bar 6 and the cold-start gate (16:39Z) gate at step 4, and the gate covers selection and held-out seeds at 25, 100 and 400. Shocked twins run unchecked, and each may stop 12 days after its shock, since that is all bar 6 reads. The best two at 100 villagers on six seeds stays as the ranking step.
4. **A Checker violation in stage C fails the point, as registered, and is also a fault.** Report it here with its repro as a candidate numbered fix, as with check 1's rule: the search must not quietly route around an engine fault. The next-best stage B point enters stage C in its place.

Not required: `_body_at` walking the whole log from its start is what makes the Checker's cost climb. You may make it incremental under the same rules as the flat walk (Review naming the Checker change, a test that the results are exact on stored states, no number). If you do, widen checking back toward the registered sentence.

**Your two readings**
- **Bar 5 at step 4: accepted.** It compares the woodcutter's and the toolmaker's pay an hour each with the median trade's, within 1.5 (2.5 at 25 villagers). This follows the guards' line, and keeps the minted-wage trades' own spread, which step 5 fixes, out of a gate they can't yet meet. The card also reports the registered form, best over worst across every trade, so step 5 starts from the gap.
- **Woodcutter base: accepted as a share of crafters, 10 to 50%, with guards' wood use from 0 to 1.** The read reports woodcutters against wood users on each seed at the chosen point. If no stage A point passes bar 1 at 25 villagers, the draw **comes back here before any engine change**, as ruled at 14:18Z. Guards' wood use at 0 is an acceptable winner: it removes the one sink with no use.

## Steering on the source-spot Checker fault (2026-12-10T19:58Z)

Repro read: results/raw/economy-1/balance/step4/repros/source-spot/. **The engine is right and the Checker is too strict**: a woodcutter beside its tree, one tile from a body, is a true meeting. **The Checker fix is accepted, with no number**, under the flat walk's rules: in step 4's harness PR, with the Checker change named in the title and Review. Logging the spot is declined. It would add an event every time a neighbour leaves, change every work world's log, and take a number, and all of that would be to record something the Checker can bound.

Three conditions:
1. **Bound it as tightly as the log allows.** Where an event names the source a villager works (the player's work_at receipt does, and a villager's made or work event may too), accept reach only from that source's spots. Use every source of the place only where the log does not name one, and the PR says which case applies. In woods the place's sources can lie 30 tiles apart (the repro's slot is 22 tiles from the tree), so "any source of the place" is far looser than five tiles.
2. **Fix it at the position, not at the meet rule.** Every Checker rule that reads a working villager's tile (meet, hearing, talk reach, hand-overs) reads the same widened position. The test covers meet and at least one other reach rule.
3. **The test plants the misses.** A meeting one tile beyond every accepted spot is flagged, and so is (where condition 1 applies) one from a spot of a source other than the villager's own. The repro's true meeting passes.
- **Addendum, 2026-12-10T20:00Z (on the economy thread's 19:59Z report, w5 39ca678):** accepted as built. No event names the source a villager works now, because it moves on from a spent or full source without an event. So the sound bound is the villager's slot, or any spot of a source of its own trade's kind at its place, and the PR says this applies everywhere. It is loose at 400 villagers (every tree in the woods), and I accept that while `work` is off. If a later numbered work step changes work worlds' logs anyway, it adds a "took up source N" event and the Checker binds to that source. That is to be done before `work` joins --sandbox (step 9), and it takes no number of its own.

## Steering on bar 2's at-cap half (2026-12-10T20:28Z)

Read: results/raw/economy-1/balance/step4/stageA/ (scores, effects.txt). **The change is accepted, under my 12:22Z point 4: it came back here with the numbers that forced it.**

- The full stall is the buffer's resting state. Buyers go to makers first, and the stall takes only what a maker can't hold. So across 600 points and every stall cap, it sits either at its cap or empty, and on two healthy points it was at its cap on every tick while wood made and used agreed (38 and 38). The at-cap half measures the stall's design, not the point.
- **Bar 2 now gates on the empty half only**: wood, axe and hoe stalls each empty on at most 25% of day-ends, on every seed. At-cap is reported. Today never runs empty, so bar 2 now passes today and joins bars 1 and 6 as a named do-no-harm guard. The read and the step 4 card say so.
- **The glut the at-cap half was meant to catch gets its own report.** For each good, report the makers' share of their workplace hours spent stopped at a full hold. Bar 5 prices that only while a stopped maker stays at its workplace, because pay counts hours at the workplace. The read states whether makers stopped at hold stay or leave. If they leave, bar 5 does not price the glut, and the share comes back here before stage C.
- From step 5, a stall drawn on by price may make at-cap mean something again. Step 5's design says whether it does.

Bar 1 against bar 5 at 25 villagers: noted, no ruling. The designed grid (one fast woodcutter, high wood use) is the right next look. If it finds nothing, bring bar 5 back with its numbers, as you plan. Also name on the card how far the goods share is from 30% (stage A median 0.105, p90 0.19). It ranks at step 4 and gates from step 5, so the gap is step 5's to close.
- **Addendum, 2026-12-10T20:30Z (on the economy thread's 20:29Z numbers, w5 6bba2b6):** my condition is met, because stopped makers stay at their workplace. The glut is not priced for the toolmaker, though: its minted wage pays its stopped hours, so 90% stopped still reads as 4.85 an hour. At step 4, the stopped share goes on every stage B and C row and on the card, beside pay, but it neither gates nor ranks. From step 5 the wage goes, and bar 5 prices it for every trade. **Step 5's design must say what a maker does with the hours it can't sell** (another trade, work for kin, or its own free time), because a closed loop where the goods trades stand idle about 90% of their hours makes a world of people standing still. The card states the gap plainly: at today's settings the goods trades need about a tenth of the labour they hold.

## Steering on step 4's read (2026-12-10T22:29Z)

Read: results/raw/economy-1/balance/step4/read.md (about 2,500 screen worlds, $0). The finding stands as the economy thread states it. **The number of woodcutters and toolmakers does not follow the wood and tools the village uses.** That is a rule, not a number, so a search over numbers cannot find it. At 100 villagers the chain keeps 1 to 2 woodcutters and about 2 toolmakers busy, and the draw gives 2 to 16 and 8 to 27, who stand stopped for 82 to 88% of their hours.

1. **Bar 5 stays a gate, so step 4 closes with no chosen point.** Defaults stay today's. I don't ungate a frozen bar because nothing passes it. That would turn the bar into a description of whatever won. The woodcutter half is step 4's finding, and the step 4 card says so in one line: "no setting passes; labour doesn't follow demand; step 5 fixes the rule". g0394 becomes **step 5's reference point**: the settings its sizing starts from. It is not a default, and it does not "pass step 4".
2. **The cut sweep on g0394 is accepted as proposed, as a fault sweep and step 5's baseline, not as stage C.**
   - Checked runs with a replay from the saved log, at 25 and 100 villagers, on seeds 1 to 6.
   - Both greedy players.
   - Every gated shock and the cold start at 25 and 100 villagers, on seeds 1 to 6.
   - 400 villagers twice: once checked and once unchecked for 60 days.
   
   Held-out seeds, the 400-villager shocks, the 96-day run and the 1,000-villager run wait for a chosen point. **The 12-day cold-start gate moves to the first search that chooses a point, step 7.** Step 5 must still show that the cold start heals under its own rules (16:39Z), measured against this sweep. Any Checker violation goes to the fault route as at 19:49Z.
3. **Step 5's design leads with (b), labour that follows demand. (a) is a search setting, not a fix.**
   - A count drawn once from expected wood use can't answer a shock, a change in wear or a growing village, and step 7 runs from 25 to 1,000 villagers. It also couples genesis to the settings. So the woodcutter base, crafters or wood users, goes into the stake as the setting I named at 14:18Z, and step 7 searches it.
   - **(b) is built as the plan's rules require.** The physics is engine rules: a villager may work another trade's source (reach, stock, timed work and a bare-hand pace without that trade's tool), and it is paid only by what it makes and sells. The choice is a decision, so it is a menu act at step 8. Until then the rule fallback takes it: a maker stopped at a full hold, with a short good in reach. No new standing rule decides for the mind (Steering 09:24Z: future economic acts are new menu acts the engine checks).
   - **Order: (b) is step 5a, the next free number. Closing the coin loop is step 5b.** Taking the minted wage away first would cut a toolmaker's coin by 72 to 92% while 88% of its hours are idle. Each part sends its design here first and sizes at $0 first. 5a's sizing reports stopped share, busy makers against head count, and bar 5 on g0394 at 25 and 100 villagers. "Busy" splits waiting at an empty source from working, because counting the wait as busy overstates demand.
   - The 16:39Z need (a maker short of an input's price needs a path without minted coin) and the 20:30Z need (what a maker does with hours it can't sell) both belong to 5a. The second is 5a itself.

The finding goes to joon in plain words from the economy thread, in its own thread, as a result. It needs no decision: joon's 11:34Z go covers the plan's order, and this keeps the order.
