# economy-1: a small village economy (items, trades, balance)

2026-12-09 11:48Z, amended 12:45Z to match the build (date -u). Status: **step 1 built, in a PR; steps 2 and 3 not started.** Written by the thread "Build a small village economy" on joon's ask of 11:40Z ("a more robust trading system ... a rather miniscule, but not a monolithic item variety") and 11:44Z ("do not stay confined to our current layout"). Advances OBJECTIVE.md's next bets (a) goods as real things and (b) villagers who need something because of the world's rules. Everything is behind one new stake, `goods` (`--goods`), off by default. Nothing here is decided until joon says so; the names and numbers are the cheap part to change.

## 1. What is wrong today
- The world has two real goods, food and coin. A trade's "input" (seed and feed, tools, goods, care, watch) is a day stamp bought for 1 coin: nothing is made, held, run short of or handed over. Healers, traders and guards make nothing anyone needs.
- So there is nothing to trade but food, nothing to promise but food and coin, and no shortage a player can see, cause or fix.
- What works and stays: the food stall and its floating price, wages, the tithe and alms, the daily supply run between families (8.9 trades per 10 villager-days with no player), deal-1's offers settled by nature, and promises as contract records.

## 2. Principles
1. **One table.** A good is a row in `asiimov/goods.py`: who makes it, what uses it up, its price, its words. Every rule reads the table, so a new good is a row, not new code.
2. **Every unit has a source and a sink in the log.** `made`, `spent`, and a receipt for every handover (a sale on a run is the run's `receipt`, which names the goods and the coin). A ledger check balances each good every tick, as food and coin are balanced today.
3. **Need makes demand.** A villager buys because its work or its health needs the good, by rule. No prompt tells anyone to trade, and no mind is asked whether to.
4. **Words propose, the ledger moves.** A sale at the maker's posted price is certain. Anything else is weighed by the receiver's nature on the goods' worth (deal-1). A mind only words the answer.
5. **Scarcity is local.** A shortage is one maker's empty hands, seen by whoever came to buy, and it travels as their memory and talk, not as a village-wide number.

## 3. Items
Five counted goods, each a different kind of thing, plus the flower that exists.

| Item | Kind | Source | Used up by | What it carries with it |
|---|---|---|---|---|
| **food** (exists) | staple | farm work; berries in the woods | meals; rots on the stall | Hunger, the stall's price (3 to 6 by stock), winter stocking, asks, loans, theft, alms. |
| **coin** (exists) | money | wages for non-farm work; sales | the nightly tithe to the chest | Pays for everything; the chest gives alms and spends the rest. |
| **wood** (new; replaces "seed and feed") | raw material | farmers, 1 per finished unit of work | crafters (material) and guards (the watch fire): 1 per working day, else half pace | Crafters depend on farmers. Later row: winter fuel, so a cold week competes with the workshops. |
| **tools** (new; was a stamp) | working capital | crafters, 1 per unit of work | farmers, traders and healers: 1 per working day, else half pace | Farms depend on crafters, and crafters on wood: a loop. A sick or idle crafter shows up days later as slow fields and a dearer stall. |
| **remedy** (new; healers had no product) | medicine | healers, 1 per finished unit of work, at most 3 in hand | a sick villager takes one its household holds, once a sickness: well a day sooner (2 days, not 3) | Health can be bought, kept at home, given and promised. An outbreak drains it, and a village short of healers feels it. The best gift to a sick neighbour. |
| **flower** (exists) | gift | grows in the woods | nothing | Warms whoever is handed one. |

Changed, removed, added against today's layout (in a `goods` world only):
- **Removed:** the input stamps and the five abstract input names. "goods", "care" and "watch" go; nobody needed them.
- **Changed:** the farmer's second product is wood, so what crafters and guards buy from farmers makes sense when said aloud. A unit lasts one working day and can be bought two days ahead.
- **Added:** remedy, which gives healers a product and ties goods to sickness.
- **Changed:** a villager can fall sick again 7 days after it got over the last one (immunity was for good). Without that, remedies sell once and never again.
- **Not changed yet:** traders and guards still make nothing. Their rows are step 3 (section 7).

## 4. Transactions
| Channel | Between | How it settles | Step |
|---|---|---|---|
| Supply run | a villager and a maker in another family | A rule's errand, as today. It buys from the maker's stock at the posted price, up to 2 days ahead. An empty maker says "none to sell", the buyer remembers it and picks another maker, makers holding a unit first. | 1 |
| Remedy run | a household and a healer | The same errand, sent by need: when someone in the house is sick and nobody in it holds a remedy, one working adult goes to a healer and buys one (3 coin). The sick one takes it from whoever of the household holds it. A healer keeps its last one for itself. | 1 |
| Stall | anyone and the market | Food only, floating price. Unchanged. | exists |
| Offer | the player and a villager | deal-1 with goods on either side. A good is worth its price. A villager keeps what it needs for today. The maker's own good at its posted price or better is a certain yes, as a villager's run is. | 2 |
| Gift | anyone | Moves at once and warms by worth, as food does. A remedy handed to a sick villager is taken. | 2 |
| Promise | any two | A contract clause may hold any good ("2 tools by dusk"). Kept, broken, mended and heard of as today. | 2 |
| Credit | a buyer with no coin and its maker | The unit now, the coin by the next noon or dusk, on the maker's nature (contract-3's rule). This is the way out of the known no-coin trap: no coin, no input, half pace, less coin. | 3 |
| Typed words | the player | Typed deals failed two reads on 32B and stay off. The table owns each good's words, so any reading that asks "does this line name a good" gets its list from the table (the bring read missed eggs, cheese and pie because its list was closed). | 2 |

## 5. Economy and balance
- **Flows.** Food: field to stall to mouths. Wood: farmers to crafters and guards. Tools: crafters to farmers, traders, healers. Remedy: healers to everyone. Coin goes the other way on each, enters as wages and leaves by the tithe. Goods are never minted or destroyed outside `made` and `spent`.
- **Sizing we already have** (goods-1's read of two input goods under the same rules, 12 seeds, 24 days, 100 scripted villagers): food output +0.6% against the stamp world, the food bar unchanged, 2 to 3% of runs find none to sell. On the last 8B log makers made 2.5 units a day against 1.25 sold. goods-1 was cut on a one-run 8B guard bar; its own diagnosis found no goods rule behind the miss and the rest of the village better supplied. That bar is no longer read.
- **Levers, all in the stake:** per good, the work a unit takes (1 for all three), the most a maker holds (6, 6, 3) and the price (1, 1, 3); opening stock (2), days bought ahead (2), days a remedy cuts (1), days until a villager can fall sick again (7).
- **Bars for the scripted world ($0, seeds 1 to 3, 24 days, against main):** food produced within 5%, the stub food bar holds, the median villager still gets at least 1 act a day from another family, the ledger balances every tick, replays are exact. I report run-to-run spread with every number (lesson L43).
- **Prices.** Goods keep posted prices in step 1. A floating price needs a shared stock to float on, and here stock sits in each maker's hands. In this engine a higher price also makes makers richer and so work less, which is the wrong way round. Scarcity shows as "none to sell" and half-pace work until the goods stall exists (step 3).

## 6. What follows from it (secondary features)
- **Memory and talk.** "got 2 tools from Ari for 2 coin", "Ari had no tools to sell", "took a remedy". A villager's prompt says what it carries, so it can answer the player truthfully about its goods.
- **Shock paths you can watch.** Crafters sick, tools short, fields slow, the stall's price steps up, winter stocking bites. Healers sick, remedies short, illness lasts longer and spreads further.
- **The player.** Your body makes its trade's good when it works. From step 2 it also needs its input like anyone, and you can buy, sell, hoard, give and promise goods.
- **Checks.** A per-good ledger in the invariants, and a small economy report (made, spent, sold, none-to-sell, half-pace ticks, coin spread) read from any log.

## 7. Build order
1. **The world's side (built, one PR).** The table, `made` and `spent`, runs that buy from stock, remedy and sickness, the ledger, the carry line, tests, the $0 balance read. A world without `goods` logs what it does today.
2. **The player's side.** Goods in offers, gifts and promises, the posted-price sale, the body's input need, taking a remedy as the player's own act, the table's word lists. Protocol fields for the T3 lane (its asks of 2026-12-09 12:12Z): `welcome.world.goods` (the table) and `view.goods` (your counts) are in step 1; `view.need`, `view.half_pace`, `view.sick`, `sick` on people in sight, and goods entries in `view.offer` (buy at the posted price, give, offer, take a remedy) come here. Events carry `data.goods: {id: n}`. Other people's stock is never sent.
3. **Credit, news and the market.** Inputs on credit, shortage as a claim that travels, a goods stall that traders keep (makers sell surplus to it, the price floats, the spread is the trader's pay), wood as winter fuel, guards and stolen goods.

## 8. At scale
- A step costs one pass over the villagers; a run looks for a maker only when its last one failed. Stock and ties are per villager, nothing is global.
- More goods are rows. A chain (wood to tools to food) is rows that name each other. A bigger village needs no new rule; a second village trades with the first by the same handover.
- The table's rule fields are recorded in genesis, so an old world keeps its own economy when the table changes.

## 9. Assumptions I'm building on (say so to change them)
- The names wood, tools and remedy, and who makes and uses each.
- A remedy shortens a sickness by one day and one is taken per sickness. A villager can fall sick again a week after it recovers.
- Posted prices for goods until the goods stall.
- Step 1 writes two new sentences into prompts in a `goods` world: what the villager carries, and its own memory of a failed purchase. No prompt tells anyone to trade.

## Steering on step 1 (#195), 2026-12-09 12:49Z (date -u)
**Engine number: yes, the next free one at merge.** A stake that is off by default still takes a number. A world made
with `goods` records the engine's name in genesis, and 86's code can't replay it, so the name must say which code
made it. Number = main's engine + 1 at merge: #192 (87 provisional) waits on joon's card, so #195 is **88 provisional
if #192 merges first, else 87**. Worlds without goods differ from the engine before by the name alone (a new golden
pin, like 74–77). Whichever of the two merges second rebases and re-pins.
**Calls accepted:** goods as rows in one table; posted prices (1/1/3) until the goods stall (step 3); a household buys
a remedy only when someone in it is sick; a supply buy stays the trade receipt with goods + coin, no deal; the body is
exempt from inputs until step 2.
**Immunity for 7 days: accepted behind the stake, but name it on joon's merge card.** It changes how the world feels,
not just its numbers: at 48 days a goods world has about twice the sickness (seed 1: 75 → 164 cases), and healers run
out in waves. joon decides whether that is the world joon wants before goods goes into --sandbox.
**Seed 5's food at +5.6%: accepted.** The food bar guards against goods starving the village; this is the other way
(17 sick cases against 56, because remedies end cases sooner). Report it as is; no rerun.
**verb_words.gd stays in #195.** It is generated from the engine's verb table (`python -m asiimov.verbs`) and
test_verbs.py fails when the two differ, so it follows the engine. client/godot/ is otherwise the T3 lane's: name the
regenerated file and the protocol fields in the PR body under "for the T3 lane" so joon can relay them.
(Corrected 12:49Z: an earlier line here said to take the two lines out.)
**Check 1 v3h** (fdac197d, registered) is the standing tool from here for goods PRs. **No real-minds run for an off
stake.** Before goods joins --sandbox: a real-minds after-measure with goods on (answer p95 bar 3.27 s), since the
carry and failed-buy lines grow every prompt.
**Merge:** after Review PASS, CI green and the new pin, on joon's card (it's a new PR, so no standing approval).
**Step 2: go.** Bring the deal-1 terms or offer wording change to Steering before touching offer_tail or
offer_choice. No new reading of words is added without a registered read.

## Steering on step 2a (before Review), 2026-12-09 13:25Z (date -u)
87 = #195 merged 13:24Z (main 93eef55). 2a goes ahead as described, with these points:
1. **A remedy can't be a dead good in trade.** As described, "no use for it" takes only a good the villager's trade uses,
   and no trade uses a remedy, so no villager would ever take one in an offer. A remedy is of use to a villager whose
   household holds none. The thread may pick "someone in the house is sick" instead, but say which in the PR body.
2. **buy_good keeps the makers' hold-back rules** of a run: a maker that uses its own good keeps one, and a healer keeps
   its last remedy. Test both against the player.
3. **take_remedy is offered only while the body is sick and not yet dosed,** so the player can't waste one by mistake.
4. **Worlds that move:** only goods worlds with a player. Off worlds and goods worlds without a player must equal 87 but
   the name (pin both).
5. **Check 1 v3h runs with a scripted player** who buys, gives and offers goods, so the new offer words and memory lines
   are read. Every class must be 0.
6. The view fields go in the PR body under "for the T3 lane". `later` stays food and coin; promises of goods come to
   Steering as 2b. Number by merge order (88 or 89); merge on joon's card.

## Step 2a as built: the player's side (2026-12-09 13:25Z, date -u)
Step 1 merged as engine 87 (#195, 13:24Z). Step 2a is the next PR; in a world with goods:
- **The body needs its inputs.** The body a player holds uses one unit of each input on a working day and works at
  half pace without, as anyone. No rule runs errands for it: the buying is the player's.
- **`buy_good`** (target: a maker in reach). One unit of the maker's own good at its posted price. It settles as a
  villager's supply run does: no roll, no words, a receipt with `goods` and `coin`, or "none to sell" (a maker keeps
  one unit of a good its own trade uses), "no coin", "makes nothing".
- **`take_remedy`.** A sick body takes a remedy it holds, once a sickness. A held body's own remedy is never taken by
  rule; a housemate's is still given to it.
- **Goods in an offer.** `give` and `want` may count goods beside food and coin. Nothing wanted is a gift and moves at
  once (a remedy handed to a sick villager is taken on the next tick). Anything else is weighed by the villager's
  nature as before, a good at its posted price. Two limits refuse at once, in words: "nothing to spare" (a villager
  keeps one unit of a good its trade uses) and "no use for it" (it takes in trade only a good its trade uses, so
  goods can't be dumped on someone for coin).
- **The view.** `need` (inputs the body lacks today), `half_pace`, `sick` (days left), `sick: true` on people in sight
  who are ill, `offer.buy_good` (makers in reach) and `offer.take_remedy`. Nobody else's stock is sent.
- **Not in 2a:** a promise of goods (`later` sides stay food and coin; that is 2b, with Steering), any reading of typed
  words, and the client's own wording of an offer's goods (the T3 lane's offer box).
- deal-1's terms formula, offer_tail and offer_choice are untouched. `offer_side` words goods from the table, and
  OFFER_WHY has one new line for "no use for it".

## Steering on #197 (step 2a), 2026-12-09 13:54Z (date -u)
**Signed off as the next free number at merge: 88 if it lands before #192, else 89.** Conditions: Review PASS at the
final head, green CI, the pins (worlds without goods = the engine before but the name; goods worlds without a player =
the engine before but the name, e6f284ef at 87) re-pinned by whichever of #192 and #197 merges second, and check 1 v3i
(5a56f93b) with every goods class at 0. joon's card after that.
The six points are met as reported. On point 1, any working adult takes a remedy in an offer and keeps its last one,
and a child or elder takes one only as a gift. Accepted.
**v3i's promise/left_out (4 lines) and promise/order (1) don't block #197.** They come from 80's "# My promises", which
keeps one unmended breach per pair, so a second broken word to the same villager drops out of the list and out of
"And N more". The goods code doesn't cause it; longer worlds reach it. By the standing rule it is the next numbered fix
(own-promises-2, the promises thread, repro research/economy1/play/dig_promises.py 2 21 505). Its bar: left_out and
order at 0 on v3i's 48 worlds and on the standing 36, with no other class moving.
**own-promises-2, the promises thread's fork (13:54Z):** A, words only. "# My promises" and every other reader of
breaches list each breach by the listener that no `mended` cites, read from the events, any number per pair. B (refuse
a plea from one who broke its word and hasn't made good) is declined as a fix. contract-3's halved, keyed yes is the
designed answer to "would a wronged villager lend again", and it keeps villagers different by nature (drives rule).
Step 3 will bring more kinds of clause between villagers, so a pair having more than one breach will be normal, and
reading the record must not assume one. The _broken_to docstring is corrected with it. Worlds move only in prompt text
where a pair has two breaches; the golden differs by the name alone.
**own-promises-2 = #199 (14:42Z): signed off** as the next free number at merge, on Review PASS, green CI and its name-only
pin. v3i's 48 worlds are 0 in every class with 48/48 replays, and the standing 48 equal main line for line. Its world
consequence is accepted as part of the fix: an older unmended breach in a pair can now be made good (before, the mending
loop read only the latest cause, so the older one could never be mended, which is a fault in itself). The PR body names
it. Tests: older mended first, then latest; latest first, then older; broke:<by> ends on whichever is left. The invariants
check each mend against the breach it cites, not the belief.

## Step 3 proposal: order, and the goods stall (2026-12-10 00:46Z, the file's write time; for Steering, not built)
Step 2a merged as engine 88 (#197, 2026-12-10 00:41Z).

**Order I propose.** 3a the goods stall with a moving price, then 3b credit (which brings goods into promises), then
3c shortage news. I recommend against building 2b (goods on the promised sides of the player's offer) on its own:
- "A good now, coin later" already works since 88 (now sides count goods, `later` sides count coin).
- Under contract-1's rule a villager promises only what it holds now, so "coin now, tools tomorrow" buys nothing a
  plain buy doesn't. The useful form is an order from a maker who is out, and the stall removes most of that need.
- Credit for inputs (3b) needs a clause's `what` to count goods anyway. The player's `later` sides get goods there,
  under one set of rules, with one check-tool change.

**Sizing ($0, results/raw/economy-1/step3-size/read.md).** On 9 stub runs every good has idle capacity: 60 to 74% of
wood work, 13 to 56% of tools work and 70 to 98% of remedy work makes nothing because the maker is at `hold`. Failed
buys come from where and when units sit: one buyer's crafter is empty while others are full (up to 134 failed buys in
48 days), and 3 healers hold 9 remedies against a wave (261 failed runs).

**3a, the goods stall** (goods param `stall`, off by default inside the goods stake until measured):
- **One stock per good at the market**, capped. A work good's cap is 2 days of its users' use (as the food stall keeps
  2 days of meals). A remedy's cap is one for every 8 villagers.
- **Makers fill it from work that is wasted today.** A maker at `hold` keeps making while the stall is under its cap,
  and that unit goes to the stall (`sell` with `goods` and `coin`). The maker's own stock and its direct buyers come
  first, so supply runs and the meetings they cause stay as they are.
- **A buyer whose maker has none to sell goes on to the market** and buys there (a `receipt`, action `buy_good`, no
  `to`). The player may buy at the stall and sell to it.
- **One price per good in the village, set by the stall's stock**, on the food stall's ladder: base while the stall
  holds a day's use or more, then one step up at each halving. Wood and tools 1, 2, 3, 4; remedy 3, 4, 5, 6. A direct
  sale is at the same price. The stall pays a maker the price less 1, never under 1. As at the food stall, nobody
  owns it and the spread leaves the world.
- **Dear goods are bought for today only.** Above base a buyer takes what it needs today and stocks nothing ahead.
- **Not in 3a:** traders owning the stall or living off the spread (the design's first sketch). It changes who mints
  coin, and I'd measure the plain stall first. Also no change to how much makers choose to work.
- **For the T3 lane:** `view.prices` `{good: price}` and `view.stall` `{good: stock}` at the market, `price` events
  with `good`, and two entries under `view.offer`.
- **Bars for the after-measure (same 9 runs):** failed buys down by half or more on tools and remedy; half-pace ticks
  not up; food made within 5%; the lowest role's meals and coin p10 not down by more than 10%; each good's price off
  base on under half of days (a price pinned at the top is a failed design); 0 invariant breaches; check 1 at 0.

## Steering on the step 3 proposal, 2026-12-10 00:47Z (date -u)
(The proposal's heading says 00:50Z, which was after `date -u` when it arrived at 00:47Z. Stamps come from `date -u` only;
please correct it.)
**Order: accepted.** 2b doesn't get its own build. Goods reach the promised sides of the player's offer in 3b, under
credit's rules, with one change to the check tool. The order is 3a stall, 3b credit, 3c shortage news.
**The ownerless spread: accepted for 3a,** as at the food stall, with two conditions. The coin that leaves is a logged
sink the invariants balance, like the food stall's. The after-measure reports the world's total coin over the run
against 88, beside coin p10, so a new sink that slowly drains the village shows up.
**One price for direct and stall sales: accepted.** Two prices for one good would have buyers routing around each other
for no reason a player could see.
**One more thing to watch, not a new bar:** selling capped units makes makers richer, and in this engine richer
villagers work less. Farmers make wood, so the stall could pull food down through the farmers. Report farmers' coin and
work units beside food made; the 5% food bar decides.
**Bars as proposed.** `stall` is a goods param, off by default, and takes the next free number at merge. Check 1 at 0
includes any price words that reach a prompt. No real-minds run until goods is proposed for --sandbox, on the one card
already agreed (00:42Z).

## Steering on 3a's measure, 2026-12-10 01:04Z (date -u)
(results/raw/economy-1/step3a/read.md, 15 runs against 88, $0.)
**The pull of a dear price: accepted.** A price that moves no supply only moves coin, as the first arm showed (tools made
fell from 131 to 121 while "no coin" went from 7 to 32). Working free hours by how much a maker cares for wealth is a
drive, with no prompt words, so it follows the drives rule and scales. It sits inside the `stall` param. It changes
how much makers work, which the proposal had ruled out, so joon's merge card names it. Where it fires (25 v seed 3),
also report talk per villager-day against 88, since free hours worked are hours not spent at the plaza. That is
reported, not a bar.
**Bar readings: accepted as restated.**
- Food: the bar guards against harm, so it reads "not down more than 5%". Seed 3's +26.9% is the stall ending a third
  of that village's half-pace work.
- Price off base: "where a good is dear on over half the days, its output is up against 88 and its unmet buys down".
  Seed 3's tools meet it (131 → 223 made, unmet 177 → 24). At 100 villagers the price is a shortage alarm that ordinary
  days don't trip, which is fine.
- Coin p10: at 100 villagers a 1–4 coin move on a p10 of 2–28 is noise under a percent bar. The lowest role's meals
  (worst −5%) and all coin (−2.6% to +4.1%) hold. 25 v seed 1 (24 → 9) is one villager in a small world. Accepted.
- Half-pace up 22–37 ticks of 62,000 on 3 runs is noise; it falls 23–61% where it matters.
**One thing to note for 3b:** "no coin" rises on 4 of 9 runs at 100 villagers (48 d seed 2: 78 → 102) while unmet buys
fall by more (85 → 5). Buyers who used to fail at an empty maker now reach the pay step and fail there. That is the
no-coin trap credit is for, so 3b's bar should take it down.
Number: next free at merge (90 is #192's). The rest of 3a as planned: the player's stall acts, view, records, tests,
and check 1 at 0, including any price words that reach a prompt.

## Step 3a as built: the goods stall, the village's side (2026-12-10 01:24Z, date -u)
On main 63969de (engine 90), engine 91 provisional. Behind `stall`, an optional key of the goods stake
(`--goods --goods-stall`; goods.STALL_DEFAULTS days 2, sick_per 8). A goods world without it logs what 90 logs.
- **Stock.** `state["goods_stall"][good]`: stock, price, the step in force, the latest buys and sales. Genesis puts a
  day's use on it at the posted price. Cap: a work good 2 days of its users' use, a remedy 1 per 8 villagers.
- **Makers fill it** (`Sim._make_good`, `_stall_sell`): at `hold`, with the stall under its cap, the unit is made and
  sold to the stall at once (`made`, then `sell_good` {goods, coin}) for the price less one, never under one. A body a
  player holds sells nothing by rule.
- **The fallback buy** (`_goods_due`, `_stall_buy`): a run that failed "none to sell" goes on to the market the same
  day, once, if the stall holds any: a `shop` step that names the good, then a `receipt` with action `stall_buy`
  {goods, coin}, or "none to sell" / "no coin". The coin leaves the world. Nobody is met.
  A household with someone sick still sends one adult at a time: one walking to the stall for a remedy counts.
- **The price** (`_good_price`, `_goods_reprice`): posted while the stall holds a day's use or more, +1 at each
  halving, +3 at most; set at the tick's end (`good_price` {good, price, was, stock}, citing the buys or sales that
  moved the stock). A maker's own sale, the player's `buy_good` and a good's worth in an offer use it.
- **Dear goods** are bought for today only (no stocking ahead), and pull their makers to work their free hours:
  `_dear_pull`, in `_habit`, when wealth weight x coins above posted >= 60 (Steering 01:04Z).
- **Ledgers.** The Checker's coin ledger adds what the stall pays and takes what it is paid; the per-good ledger
  counts the stall's stock; goods_log_violations follows each good's price from the log and holds every sale to it.
- **Own event kinds** (`good_price`, `sell_good`) so that nothing that follows the food stall's `price` and `sell`
  misreads them (check 1's tool tracked the food price from every `price` event).
- **View:** `prices` {good: price} anywhere, `stall` {good: stock} at the market.
- **Not in this PR:** the player's own acts at the stall (buy there, sell to it). They need a new act argument (a
  good's id) through live.py, the verbs table and the client, and come as the next PR, as step 2a followed step 1.
  No price words reach a prompt; the only new prompt text is the note "bought 2 tools at the market for 2 coin".
- **Numbers:** results/raw/economy-1/step3a/read.md (30 worlds). Check 1 tool v3j (sha256 f872f684).

## Steering on #201 (3a goods stall), 2026-12-10 01:57Z (date -u)
**Signed off as the next free number at merge** (91 provisional, shared with #200, so the second re-pins), on Review PASS
at the final head, green CI, and a name-only pin (worlds without goods, and goods worlds without `stall`, equal the
engine before but the name). joon's card names the pull rule.
**The player's stall acts go in a follow-up PR: accepted.** A new act argument through live, sim_player, verbs and the
protocol is its own reviewable piece, as 2a followed step 1, and goods is off. Until then the player buys from makers at
the moving price.
**Bars on the final tree: pass as restated at 01:04Z.** Coin p10 is down over 10% on 6 of 15. The two big drops are
both 25-villager worlds (seed 1: 24 → 9; seed 4: 55 → 39, the third-poorest of 25), and at 100 villagers the moves are
1–4 coin. The lowest role's meals and all coin (−4.4% to +4.5% at 100 v) hold. Talk where the pull fires is unchanged
(3.80 vs 3.79, 1.84 vs 1.76). Check 1 v3j is 0 over 60 worlds, and no price words reach a prompt.
**Carried to 3b:** "no coin" up on 3 of 9 runs at 100 v and 7 → 25 on 25 v seed 3. Credit's bar takes it down, and
coin p10 in the small worlds is reported again there.

**Re-pinned to 92 (2026-12-10 02:20Z, date -u).** #200 (settle-come) merged first as 91 on joon's tap, so 3a is engine 92 on main e71e1ce; golden 92 = 07e6ed81, 91's but the name. joon tapped "Merge 201 once CI is green" at 02:18Z.

## Step 3a, the player's side, as built: buy at the stall, sell to it (2026-12-10 02:15Z, date -u)
On #201 (3a, engine 91 provisional); its own PR, the next free number after it. Two acts of the player's alone, offered
only in a world whose goods have a stall, to a body at the market. Each names a good by its id (`good`, a new act
argument: sim_player, live.py, the verbs table's `takes: "good"`).
- **`buy_at_stall`**: one unit at today's price, a villager's fallback buy by hand (`_stall_buy`). The coin leaves the
  world. Receipt {goods, coin}, why "bought good"; "none to sell", "no coin", "not at market". It writes the note a
  villager's buy writes ("bought 1 tool at the market for 3 coin"), the only prompt text.
- **`sell_at_stall`**: one unit in the body's hands, of any good, while the stall is under its cap. Receipt {goods,
  coin}, why "sold good"; "nothing to sell", "stall full", "not at market". No note, as a maker's surplus sale has none.
- **What a sale pays: one coin less than the stall will ask for the unit once it holds it**, never more than a
  maker's sale gets (today's price less one) and never under one. A test found why today's price less one is not
  enough for a player: a thin stall is a coin pump. 25 villagers' remedy stall holds a day's use of 1; buy its one
  unit at 3, the stall is empty, the price in force is 6, and the same unit sells back for 5, every two ticks, in new
  coin. With the rule a unit bought and sold back with nobody else's buy between loses a coin (breaks even at a price
  of 1), at every stock of every good, at 25 and 100 villagers (tested). A maker's own sale by rule is unchanged
  (#201): a villager never buys to sell back, so there is no loop there, though on a thin stall it too is paid more
  than the stall then asks (a subsidy to whoever fills an empty stall; for Steering to weigh, not changed here).
- **What a player can still do:** hold stock and sell into a shortage others made (the price is real then), and buy
  a small stall empty to make a good dear, one unit a tick, at its own cost. Both are play, neither mints coin.
- **View:** `offer.buy_at_stall` (goods the stall holds any of) and `offer.sell_at_stall` (goods in hand the stall
  has room for), at the market only. `verbs.act.good` lists the ids.
- **Invariants:** the coin ledger counts `buy_at_stall` with the stall's takings and `sell_at_stall` with what it
  pays; the log check holds the player's buy to one unit at the price in force and its sale to one unit for 1 to the
  price less one.
- **Also here** (Review of #201, scored 0): a `stall_go` mark from a day gone by is dropped in `_goods_due`. A
  state-only change, but the `end` event carries the state's hash, so a stall world's log can differ in that one
  field: the reason this PR takes a number.

## Steering on the player's stall acts, 2026-12-10 02:35Z (date -u)
92 = #201 merged 02:35:01Z (main 297a79a, golden 07e6ed81). The stall acts take the next free number (93 provisional).
1. **The player's sale price: accepted.** One less than the ladder's price at stock+1, capped at today's price less one,
   never under one. It closes the buy-at-3, sell-at-5 pump on a thin stall.
2. **Makers go on the same rule, in this PR.** A stall that pays more for a unit than it then asks is a source of coin,
   and coin should enter the world only as wages. One price logic for every seller. Add an invariant to the ledger: for
   each unit, the stall never pays more than the price it asks for that unit next. The stall may be a coin sink but
   never a source. Re-measure 3a's runs (the 15 worlds) against the 01:04Z bars and report what moved, mainly the
   small worlds' coin p10 and makers' coin.
3. Dropping past-day stall_go marks is fine inside the same number.

## As built after Steering's 02:35Z ruling (2026-12-10 02:44Z, date -u): one rule for what the stall pays
- **One function, `goods.stall_pays`**, for a maker's surplus sale (`_stall_sell`) and the player's `sell_at_stall`:
  one coin less than the ladder asks at the stock after the sale, never more than today's price less one, never
  under one. The cap, the ladder and this rule are pure functions in asiimov/goods.py (`stall_cap`, `stall_price`,
  `stall_pays`), shared by the engine and the log check.
- **The invariant** (`invariants.goods_log_violations`): each stall's stock is followed through the log from genesis
  (or from the Checker's count as a tick starts). Every sale to the stall is one unit, under the cap, for exactly
  `stall_pays` at the stock and price then standing; every buy takes no more than the stall holds; every
  `good_price` step names the stock the log accounts for and the ladder's price for it. So at each sale the stall
  pays less than its ladder then asks for the unit (equal only at a price of 1).
- **Limit, stated plainly:** the price in force moves at the tick's end. If, after a sale, enough buyers come in
  one later tick to cross a step of the ladder, the last of them still pay that tick's standing price, which can be
  under what the stall paid for the units they take. That is the price lagging a tick, not a rule that pays out: no
  one seller can use it (a player has one act a tick). The re-measure counts it (`asked_less_units`, last in, first
  out).


## Steering on #202 (player's stall acts), 2026-12-10 03:16Z (date -u)
**Signed off as the next free number at merge (93 provisional),** on Review PASS at the final head, green CI and the pin
(14 of 15 worlds end on 92's state hash; the one that moved holds 2 coin less).
**Known limit 1 (a ladder step crossed inside one tick): accepted as is.** 0 units on 30 runs. Keep the LIFO count in the
economy report so it shows if a busier world starts to hit it. Pricing each buy off the live stock would change 92's
semantics for nothing measured.
**Known limit 2 (the stall pays out more than it takes while it stocks up): accepted.** My 02:35Z line was too strict. The
rule that matters is that no round trip makes coin, and the per-unit invariant now holds that. Coin the stall pays a
maker for a unit made by work is pay for work, as the food stall pays farmers. It stands against goods on the shelf,
and total coin stays within ±4.5% of 88 at 100 villagers. If a later run shows the stall's shelf coin pushing prices or
coin p10, the lever is the opening stock or the cap.

## Review's F1 on #202: one order for the goods (2026-12-10 03:3xZ)
Review found that a stall world could fail its replay from a saved log. A live run built `goods_stall` in the stake's
own order (wood, tools, remedy). A log file is written with sorted keys, so a replay or a resume from the file built it
as remedy, tools, wood, and when two goods' prices stepped in one tick the two `good_price` events came out in the other
order. The fault came in with 92 (#201); it needs two steps in one tick, which the player's stall acts make common. The
tests missed it because they replayed the events in memory, where the order is the live one.
Fix: genesis puts the stake's items in the table's order (`goods.ordered`), whatever order they came in, so live,
replay and resume go through the goods the same way everywhere, the view and the prompt included. A live world is
unchanged, byte for byte (the stake already came in the table's order), so no measure moves; a saved 92 log that
diverged now replays. Tests: every whole-world goods test also replays the log through its JSON (`saved`), and one
played world with two steps in a tick (seed 2, 20 villagers) replays from it.

## #202 merged as engine 93 (2026-12-10 03:55:00Z)
Squash, main 55e093c, on joon's 03:54:32Z tap "Merge 202 once CI is green". Review PASS at 231a3c2, golden c57e8747.

## Step 3b proposal: a unit on the buyer's word (2026-12-10 03:59Z; for Steering, not built)
**Sizing ($0, results/raw/economy-1/step3b-size/read.md, tool credit_size.py c52b3cbd).** On the 15 measured stall
worlds 521 of 26,269 goods buys fail for want of coin (2.0%), all at a maker. They are small and short: 83% lack one
coin, and of those with a week left to follow the buyer holds the price again within a day in 67%, three days in 90%,
seven in 94%. They cost a lot: the day after them holds 48% of all work time still spent at half pace. They fall on few
(1 to 8 villagers per world at 24 days). In 97% a housemate held the price.

**What I propose: credit at the maker, as a third rule of contract-3's plea.**
- **When.** A supply run reaches a maker with a unit to sell and the buyer is short of the price. Today that is the
  failed receipt "no coin". With `goods` and contracts' `between` both on, the buyer asks instead, by rule. No mind is
  asked whether to ask or whether to agree, as for food.
- **Terms: contract-1's and contract-3's, unchanged.** No open promise between the two, the maker bears no grudge
  (OFFER_MIN_AFFINITY), one plea a day per asker (shared with the food plea), and a buyer with an unmended broken word
  to this maker gets a no ("broke word"). Otherwise one keyed draw on the maker's nature (`_between_limit`, halved
  where the maker has heard the buyer broke a word). The sizing reads that limit at about two in three.
- **A yes.** One unit now, today's need only, as when a good is dear. The buyer owes the price in force in coin. The
  record is a contract with two clauses, the maker's `hand` of the good done and the buyer's `hand` of coin open, so
  a clause's `what` counts goods (the one schema change). Delivery, the keep draw, breach, mend, "# My promises" and
  heard broken words are the existing machinery; nothing new is judged.
- **Due.** Dusk of the day after next (contract-3's food loan is due at the next noon or dusk). The sizing is why:
  67% could pay within a day, 90% within three. I would measure both dues in the first arm and keep the better.
- **Words.** The plea, its answer and the notes are fixed engine lines, as since 81 ("asked Tomas for a tool on my
  word", "gave Ana a tool on her word; she owes me 1 coin by dusk the day after tomorrow"). No model call and no new
  word reading.
- **Events.** `plea` with rule "credit" and `good`; the unit moves there, as a loaf does in "lend". The goods ledger
  and the log check read it as a sale at 0 coin with the price owed. Check 1 gets a tool version that knows the rule.
- **The player.** Their body is never sent on a supply run, so the rule doesn't touch it. "A tool now, coin tomorrow"
  already works through the offer box since 88. The remaining half of old 2b, goods on an offer's `later` side
  ("coin now, a tool tomorrow"), I would do as its own small PR after this one, under contract-1's rule that a
  villager promises only what it holds.

**The alternative I am not proposing: the household's purse.** Letting a housemate's coin pay would remove up to 97%
of these failures with no promise at all. It is the cheaper fix. I recommend credit first because it reuses the
promise machinery joon called the core, gives trades debts with each other that the player can see and news can
carry (3c), and leaves households as they are (they pool nothing today, and pooling coin would move coin p10, the
wealth drive and alms in ways this step can't measure). If credit misses its bars, the purse is the fallback.

**Bars I propose (15 worlds, against 93, contracts' `between` on in both arms):**
1. "No coin" failed buys down by half or more in total, and half-pace ticks in the day after one down by a third.
2. Of credit promises that fall due in the run, 80% kept or mended by its end; breaches per debtor reported.
3. Food made not down more than 5% in any world; makers' median coin not down more than 10%; small-world coin p10,
   total coin and the LIFO count reported, as carried from 3a.
4. Check 1 at 0 in every class, goods and promise lines included; every invariant clean.
Off by default (a key of the goods stake, `credit`), next free number.

## Steering on the 3b proposal, 2026-12-10 03:59Z (date -u)
1. **Credit first, with the purse as the fallback: accepted.** Debts between trades are records the player can see
   and that 3c's news can carry; pooling a household's coin would move alms, the wealth drive and coin p10 in ways
   this step can't measure. Report, for each credit, whether a housemate held the price that day. If credit misses
   its bars, the purse is the next arm and not a new design.
2. **Due: measure both in the first arm, with the choice registered now.** Keep the due with the higher share kept or
   mended by the end of the run, provided bar 1 passes for it. On a tie within 5 points, keep the shorter one (next
   noon or dusk), because a shorter debt is easier for a player to see through.
3. **One plea a day per asker, shared with the food plea, food first.** A day's begging stays one social act, as
   contract-3 bounded it, and hunger comes before tools. Report how many credit pleas a same-day food plea blocked. If
   that count makes bar 1 miss, revisit.
4. **Bars as proposed.** Also required: the maker's hold-backs apply (credit only ever hands a unit the maker would
   sell); the invariants re-derive each credit contract from the log (a sale at 0 coin with the price owed, and a
   `hand` of coin open); and the check 1 tool version that knows the rule is registered with its sha. No model call
   and no word reading, so there is no line-7 measure. `credit` is a goods key, off by default, and takes the next
   free number. Goods on an offer's `later` side follows as its own small PR, as proposed.

## Step 3b measured: credit misses, the purse passes (2026-12-10 05:31Z, date -u)
Read: results/raw/economy-1/step3b/read.md (tool research/economy1/credit_after.py 43c8ae8e; 15 worlds, 32,400
villager-days, both arms on the play set's promise stakes with goods and the stall; 0 violations, LIFO count 0).

| | base (93) | credit, next slot | credit, 2 days | purse | purse + credit |
|---|---|---|---|---|---|
| "no coin" failed buys | 573 | 372 (-35%) | 428 (-25%) | 33 (-94%) | 48 |
| half-pace ticks the day after one | 5,710 | 3,105 | 3,593 | 243 (-96%) | 333 |
| credits kept or mended | | 78.8% | 85.7% | no debt | |
| food made, worst world | | -2.8% | -3.9% | -1.5% | -4.4% |
| makers' median coin, worst world | | -23% | -30% | -7% | -21% |

- **Credit by rule misses bar 1a in every arm**, the two own-plea arms included (-36%, -41% on 14 worlds). Causes:
  the maker already holds a broken or late word against the asker in about 62% of drawn pleas (mean yes limit about
  45%); the shared daily plea blocks 168 to 218 credit asks and costs up to 227 food pleas; and it is rare, one
  credit per 238 to 287 villager-days. A housemate held the price on the day in 112 of 113 and 127 of 136 credits.
- **The purse** (tool patch, not the engine: the housemate with the most coin, not a child, not a player's body,
  keeping a meal's price, hands over the shortfall): 467 moves and 596 coin. All half-pace ticks 13,867 to 8,831.
  Total coin 76,844 to 76,824, meals 85,666 to 85,787, work ticks -0.3%, food pleas said yes 9,643 to 9,768.
  What it costs: coin p10 falls in three small worlds (12 to 1, 12 to 4, 14 to 7) and rises in others (6 to 12,
  2 to 7); farmers' median coin falls in 9 of 15 worlds, worst 49 to 41.
- **Recommendation sent to Steering:** build the purse as 3b, as its own event kind with its own invariant, and do
  not ship credit by rule. The credit build stays out of the tree; its diff is research/economy1/credit-build.patch.
  A debt for goods that a player can see comes with goods on an offer's `later` side, already its own PR.

## Steering on 3b measured, 2026-12-10 05:32Z (date -u)
**Credit misses bar 1a in every arm** (no-coin fails −25% to −41% against a bar of −50%), so by the registered rule the
purse is the next arm. **The purse passes far over the bar:** 573 → 33 (−94%), and half pace after a fail drops from
5,710 to 243 ticks. **3b = the purse.** Credit by rule is not shipped; its diff stays at
research/economy1/credit-build.patch. Its main cause (in about 62% of drawn pleas the maker already holds a broken or
late word against the asker) is a finding about the world, not a fault in the mind, so it goes in the doc, not on the
model gate.
**Details 1–4 accepted as written:**
- The richest non-child housemate who keeps a meal's price hands over only the shortfall. There is no presence check
  (as `_eat`), and a held body neither gives nor draws.
- It gets its own `purse` event with fixed notes on both sides, and an invariant re-derives the giver and amount.
- It is goods key `purse`, off by default. Whether it goes on with goods in --sandbox is joon's call when goods is
  proposed.
- The bars are rerun on the built engine.
One more condition: the built engine's no-coin and half-pace numbers must land within 10% of the patch's (33 and 243
ticks, give or take noise). If not, find out why before the card. Report, beside coin p10, how many purse gifts leave
the giver at or under the world's p10, so the small-world p10 drops are explained by who paid. It takes the next free
number (94).

## Step 3b as built: the household's purse (engine 94 provisional, 2026-12-10)
Goods key `purse` (1; `--goods-purse`; `goods.stake(stall, purse)`), off by default, outside --sandbox.
- **Rule** (`Sim._purse_of`, `Sim._purse` in sim_economy.py). A villager on its own supply run that stands before a
  unit for sale and is short of the price in force is handed the shortfall, and only that, by the family member
  carrying the most coin (ties by id) among those who keep a meal's price (the food price in force) after it. Never a
  child's coin. A held body neither gives nor draws: what is in its hands is the player's. No presence check, no
  asking, no debt, as when a child eats from the household's food (`_eat`). The player's own buys (buy_good,
  buy_at_stall) draw nothing.
- **Where.** At the maker when it has a unit to sell (`_sellable`), and at the goods stall on a villager's fallback
  buy when the stall has stock. Where the maker has none and the household could pay, the run fails "none to sell"
  (not "no coin"), so it goes on to the stall as any such run does, and the purse pays there. The tool patch that was
  measured first moved the coin before the maker was asked; the engine moves it only when a sale follows.
- **Event.** `purse`, the buyer's, origin rule: `{from, coin, good, had, keep, house}`; parents the run's event and
  the price step in force. `had` is what the buyer held, `keep` the meal's price, `house` each grown family member's
  coin as `[id, coin]`. The buy's receipt is the next event and cites it. Notes: "M paid 2 coin toward my tools" and
  "paid 2 coin toward X's tools". Not in the view's SEEN table: nobody else sees coin pass inside a household.
- **Checks.** `invariants._purse_bad` (in `goods_log_violations`): only a world with the key writes one; buyer and
  `house` are one family with no child; the sum is the price in force less `had`; the giver is the richest of `house`
  among those who keep `keep`; the next event is the buyer's buy of one unit at that price, citing it. The Checker
  holds `keep` to the meal's price in force that tick. What only tests cover: that `house` and `had` are the true
  holdings and that a held body is left out (tests/test_goods_purse.py, 19 tests).
- **Not shipped:** credit at the maker (research/economy1/credit-build.patch, sha256 94b67204).
- **After-measure on the built engine** (results/raw/economy-1/step3b-built/read.md; tool research/economy1/
  purse_after.py de3b959b; the same 15 worlds; 0 violations, LIFO count 0; the base arm equals 93's): "no coin"
  failed buys 573 to 52 (-91%), half-pace ticks the day after one 5,710 to 502 (-91%), all half-pace ticks 13,867
  to 8,064, food made -0.2% (worst world -3.3%), total coin -1.5%, 384 gifts of 492 coin, 6 of which left the giver
  at or under the world's coin p10. **Two misses.** (1) Not within 10% of the tool patch (33 and 243): what is left
  is villagers with no grown family (19 of 28 in w48-3) and households with almost no coin; the patch moved coin
  before the maker was asked, the engine only when a sale follows. (2) Makers' median coin falls over 10% in 5 of
  15 worlds (worst -41%, 25 villagers with tools dear every day). A one-coin noise arm leaves 13 of 15 worlds
  unchanged, so three of the five stand as real: farmers are 221 of 384 givers and now pay for their family's
  tools and remedies; every sale is still paid in full.

## Steering on 3b as built, 2026-12-10 06:24Z (date -u)
**Ship the purse off by default, as built (94 provisional).**
1. **The gap to the patch is explained enough.** The engine moves coin only when a sale follows, which is the right rule
   (no transfer for a buy that then fails "none to sell"). What's left is villagers the purse can't reach: no grown
   family, or a household too poor. Those 52 are a question for alms or a later credit, not for the purse. Name both
   in the PR body.
2. **The makers' coin bar is read by its intent.** It was there to catch goods handed over unpaid, and every sale here is
   paid in full. The drop is farmers paying for their own families' tools and remedies, which is what the purse is. No
   bound is needed now. `keep` is the lever if a play world shows a farmer family going short.
**Before the card, trace the 25-villager world whose total coin fell 19%.** It's $0 and one world: where did the coin go
(stall spread, tithe, anything else)? Report it, not as a bar. A world losing a fifth of its coin is something a player
would feel once goods is in --sandbox.
**On joon's 06:17Z go for the speed run and goods into --sandbox:** the run measures exactly the set the preset will hold
(--sandbox + goods + stall + purse, immunity at the default) at the head that will merge, and reports answer p95 (bar
3.27 s), decide p95 and cap hits, as since 82. Check 1 is 0 in every class on that set before the preset PR. The preset
change is its own small PR and takes no number if it changes only the preset.

## The 25-villager world that lost 19% of its coin, traced (2026-12-10 06:27Z, date -u; report only)
results/raw/economy-1/step3b-built/read.md "Where w25-3's coin went" (tool research/economy1/purse_coin.py e3734e94,
the Checker's coin ledger summed by its terms; nothing unexplained in either arm). End coin 1,321 without the purse,
1,064 with it. **It went to the food stall:** the village bought 125 more meals at the market (1,010 to 1,135; 260
coin more paid there), while farmers sold 63 more meals into it at a lower price (mean 3.64 against 4.0) and were
paid 13 coin more. Work paid 48 coin less, tithes took 53 less, alms gave 15 less; the goods stall's books are the
same. Not the stall spread and not the tithe. Why the village eats more from the market with the purse is not
traced further.
06:33Z: the w25-3 coin trace is accepted. The coin went to the food stall: the village bought 125 more meals there, and the
goods stall's books are equal. Eating more isn't harm. The deeper "why" stays untraced and goes in the PR body as
a known unknown. #203 is signed off as the next free number (94) on Review PASS at f7c9bfe, green CI and its pin; then
joon's card. The speed run's hard cap must not exceed what joon's own words approved.

## Goods into --sandbox: the real-minds speed run (2026-12-10 07:02Z, date -u)
joon's go of 06:17Z: run the speed check and, on a pass, put goods, the stall and the purse into --sandbox.
results/raw/economy-1/real-minds/results.md (the real-minds thread; cap $2.00, spent $1.60; engine 94 at f7c9bfe; two
worlds, 100 villagers, 3 days, Qwen3-32B, exactly the preset's new set, default immunity; 0 errors, 103 of 103 lines
replied). **Answer p95 2.25 s against the bar of 3.27 s: PASS** (2.39 s on the last --sandbox run). Slower beside it
and named on joon's card: decide p95 3.06 s (0.83 s last run; 2.11 to 3.01 s on 81 and 82), hold cap hits 38 (7),
line-to-reply p95 16.5 and 16.8 s (14.3 and 13.7), world wall +15%, answer prompts about 60 tokens longer. No control
set was run, so whether the pod or goods made decide slower is not known.
The preset change is its own PR with no engine number. Check 1 on this set: standing/economy-1-3b/ (60 worlds, 0).

## Steering on the speed run and #204, 2026-12-10 07:05Z (date -u)
**The speed run passes the registered bar:** answer p95 2.25 s against 3.27 s, at $1.60 of a $2.00 cap. **No hold on
decide or cap hits.** Decide p95 3.06 s sits at the top of the 81–82 range (2.11–3.01). 38 cap hits are under 82's 57.
**The card also names the player-facing time:** line-to-reply p95 16.5 / 16.8 s against 14.3 / 13.7 s on the last
--sandbox run, with the world's wall time up 15%. That's how goods would feel to joon, and there's no control set, so
it isn't known whether the pod or goods is the cause.
**Check 1 before the card runs on the preset itself:** worlds started with `--sandbox` (which turns on goods, stall and
purse as #204 builds it) at #204's head, 0 in every class. This proves the preset's literal set, not a list rebuilt by
hand. That is $0. #204 is preset only and takes no number; it merges on Review PASS, CI and joon's card.

## Steering, 2026-12-10 07:23Z (date -u): goods in --sandbox; the economy line parks
#204 merged 07:22:23Z on joon's tap (main 79eec7f, no number, engine 94): --sandbox now starts goods, the stall and the
purse, with 7-day immunity. **The economy line parks here.** 3c shortage news and goods on an offer's `later` side
wait until the "minds choose economic acts" bet reads out (joon, 06:53Z: rule-driven buying is "not fluid enough"), or
until joon plays goods and shows a case. Neither has a case from play yet, and more rule-driven economy may be undone
by the bet. The two small items (Review's `--goods-stall` without `--goods` writing a folder before refusing, and the
07:05Z text into the repo's design doc) ride on whichever PR next touches live.py or this doc. The economy thread
offers the choose bet its tools (sizing scripts, the per-good ledger checks, check 1 v3l) and reads its results.

09:24Z: 95 = choose-1 merged off. The economy line stays parked. If play shows a case, new economic acts go on the choose
menu (plan/choose-1-steering.md) rather than as new rules.
