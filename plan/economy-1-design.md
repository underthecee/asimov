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
