# Client protocol

2026-11-09. Status: protocol 3 (B10; protocol 1 was PR 1, protocol 2 adds the inhabitant scope of
plan/player-body-spec.md, protocol 3 is time-1: a walk (time-1a) and every act but `say` (time-1b) is applied and answered the moment
it arrives, and its `early` message carries the body's new view). Implemented by `asiimov/live.py` and `asiimov/inhabitant.py`.
Specs: plan/2d-env-eval.md and plan/client-form-factor.md in the shared folder.

The engine is the only source of truth. A client renders what the engine sends and sends intents.
It never sends state, and nothing it computes (interpolation, its own clock) is stored or sent back.

## Transport
WebSocket (RFC 6455), text frames, one JSON object per frame, UTF-8. Default `ws://127.0.0.1:8765/`.
A frame over 1 MiB from a client closes the connection. Server frames can be larger (a backlog chunk
with long mind outputs), so a client raises its inbound buffer (Godot: `inbound_buffer_size`).

Every server message carries `"protocol": 3` and `"engine": "<ENGINE_VERSION>"`. A client that sees a
protocol it doesn't know disconnects. A new engine version needs no protocol change unless a message
changes shape; new event kinds can appear in any engine, and a client ignores kinds it doesn't draw.

## Ticks and views
The world steps in ticks of 10 sim-minutes (144 a day). "View tick N" is the state between ticks:
tick N-1 has run, tick N hasn't. An intent received while the view is at N is applied when tick N
runs. Wall-clock time paces the runner but never enters the engine, the log or the state hash.

## Scopes
The first message names a scope. The scope decides what the server sends; it is fixed per connection.

| scope | sends |
|---|---|
| `god` | everything: genesis (population with souls, map), every event with its mind output, every villager's view. Dev and review. Accepts `control`. |
| `inhabitant` | only what its villager perceives (below). Never another villager's soul, traits, params or mind output, nor its own villager's numbers. |

### The inhabitant scope
`hello` names the body: `{"type": "hello", "protocol": 3, "scope": "inhabitant", "agent": 4, "since": 0}`.
The runner possesses it for the inhabitant (a `possess` player event at the next tick). One body is held
at a time in a world: a hello while any body is held gets the error `body_taken`, and an `agent` that
isn't a villager's id gets `bad_agent`. When the inhabitant disconnects, the runner records `release`
and the villager's mind deliberates again. While an inhabitant is connected, god scope keeps `fire` and
gets `inhabited` for `possess`, `release` and `act`.

If the world reopens (after a crash or a stop) with an inhabitant's body still held, a hello for that
same villager claims it with no new `possess`. If nobody does within 36 ticks, the runner records
`release`. The 36 ticks count from the reopened view tick, or from the tick after the scheduled
`possess` when a crash re-run left the view before it. A body possessed from god scope is left alone, as it is when a god client
disconnects.

An inhabitant sends only `act` (anything else gets `scope`). After an hour (6 ticks) with no `act`, its
villager's own mind deliberates again; the next `act` takes the body back (plan/player-body-spec.md).
It gets:
- `welcome`: `world` is `{map, ticks_per_day, me: {id, name, role, family, home}, family: [{id, name, role}], people: [{id, name, role}]}`,
  and, only in a world that has goods (economy-1), `goods`: `[{id, label, plural, price, maker_role, use, user_roles}]`,
  the world's goods as a table (`use` is `work` for a day's input or `sick` for a remedy), so a client hardcodes none;
  plus `view_tick`, `paused`, `tps`, `verbs` (`act` only), its first `view`, and `talk`: `{consent, typed}`
  (text-1). `typed: 1` means a line said with no `move` may be given 1 food, so the say box needs no chip hint;
  `consent` is `nature`, `mind` or `private` (who answers a line said with a chip). The villager's decision is
  never sent: neither its `mind_decide` (a mind event) nor a `decided` roll.
  typed-acts (engine 100): `talk` also holds `answers: 1` or `hands: 1` in a world started with that key, and
  neither in any other. With `answers`, a line with no `move` said to a villager whose ask stands with the body is
  read as the player's yes or no: a yes arrives as the body's own `receipt` for `agree` ("said yes"), a no as one
  for `decline` ("said no"), and the asker's receipt follows as after the chip; any other line leaves the ask
  standing. With `hands`, any other line with no `move` may be a gift made as it is said ("here, take two coin"):
  it arrives as the body's own `receipt` for `give_food` or `give_coin` (`to`, and the count under `food` or
  `coin`), refused with "no food to give" or "no coin to give" when the body holds fewer than the line says, or,
  where the gift is exactly what the body owes that villager, as its `receipt` for `settle`. Each such receipt's
  first parent is the reading's event, which is not sent (a mind event), where an act's is the `act`. A chip and
  its words are one gift: after the body's `agree` (tapped or typed), `give_food`, `give_coin` or `settle` handed a
  villager food or coin, the next line to them that speaks a gift of a good it handed them moves nothing and sends
  no receipt, unless another act toward them came between or an hour of the world (6 ticks) has passed. The `agree`,
  `decline`, `give_food`, `give_coin` and `settle` acts are unchanged, so a client may keep or drop their chips;
  paying a debt back, an offer, a sale and handing a thing are not read from words.
  buy-words (the two-step buy, engine 106): in a world whose talk stake holds `buy` (--typed-buy; in --sandbox since the two-step buy, new worlds only),
  a typed line that asks to buy food, where the villager would sell, is answered by the villager's quote ("I can sell
  you 1 food for N coin. Do you want it?") and nothing moves. The quote is an ask aimed at the body, as a villager's
  own ask is: an `ask` event with `action` `sell_to` (and its `price`), and an entry in the view's `asks` with that
  action. The body's `agree` (chip, or with `answers` a typed yes) buys it: the same `deal` as a chip's sale (`move`
  `wants_to_buy_food`, `food` 1, `coin`), with `typed: 1`. `decline`, silence for its hour, or a release ends it with
  the seller's receipt for `sell_to` ("declined" or "not taken") and moves nothing. A typed yes naming less coin than
  is due is refused ("price"). With `hands` on too, coin the buy line handed the seller counts toward the price.
- `events` backlog and `tick` messages carrying only events it would witness: its own, those naming it
  (`data.with`, `to`, `target` or `household`), public ones (`fire`), and, on the tick they happen,
  those by people at its place. Of another villager's events it gets only what that villager does in
  plain sight, by kind and field (`inhabitant.SEEN`: activity, arrive, wake, sleep, talk, meet, snub,
  eat, sell), plus a receipt whose `to` names it (with `answered` when the player answered it), except one that failed as
  "target not here" or "target asleep". An ask, gift or visit aimed at it adds `data.says`, the
  actor's own reason in its words (plan/player-body-spec.md, "reasons as words"). Never another's intent_*, plan_receipt or day_rhythm.
  hold-1 (a world started with `--hold`): its own `activity` event carries `"idle": true` when its body's
  own day took it away after an hour with no order, and `"bedtime": true` when the world walks it home to
  sleep. The client words both, and its own `eat` as a meal the body took by itself, with the food it
  left (`"left": n`, on a possessed body's own meal only).
  hold-2: a `reply` the engine marked `"apart": true` (spoken once the inhabitant's body was out of reach)
  reaches it without `says`, and only while the speaker is in sight; a backlog leaves it out. The client
  words it as an answer too far off to hear.
  hold-2: when the hour runs out with no step of the player's running, the body gets one `handback` event
  per order (`"still": n`, the ticks it stood since that order: 6 after an act or a walk, 18 after a
  `go_to`), wherever it stands. The client words it as the hand-back; the `idle` step that may follow
  reads as the body going on with its day.
  free-body (engine 97; a world started with `--hold-free`, which `--sandbox` sets): the body is the
  inhabitant's until it leaves, and none of the three paragraphs above happens to it. It gets no `idle` or
  `bedtime` activity, no `handback` and no `sleep`; no act is refused as `asleep`, `bedtime` or `falling asleep`;
  its own mind is never asked, so nothing plans or acts for it. A sleeping body gets up at the hello (a `wake`
  with `"free": 1`). `view.plan` is what the villager planned before it was taken (empty for a body taken in
  its sleep) and never runs; `view.asleep` stays false. Its own `eat` still arrives. No villager's rule `talk`
  or `snub` is with it (it talks only by its own lines), and at its workplace its work makes something only in
  the body's own waking hours (from its own morning to the bedtime that morning set; through its own night it
  stands there and no `produce` comes). Its own `work_at` at a source (a `work` world, engine 96) is its
  inhabitant's act and works at any hour. `welcome.world.free` is `true` in such a world and absent in any
  other, so a client knows at the hello, whether the body was asleep or awake. A world started before
  engine 97, or without the flag, keeps its hour and its bedtime.
  relay-1 (a world started with `--relay`): nothing new is sent. `tell`, `tell_due`, `told` and `lapsed`
  are no inhabitant's to see, and a `talk` or a `reply` reaches it without `claims`, `tell` or `tell_no`.
  relay-3 (`--relay-come`): `came` (`"to"`) is sent to the one it names, wherever it stands: someone it asked
  for, through a villager, has come to it. `come`, `come_due` and `come_lapsed` are no inhabitant's to see.
  A backlog has no co-presence history, so it carries only its own, naming and public events. No mind
  event is ever sent (its own plan is in the view), and every event is sent without its `mind` record or
  chance-stream fields.
- `tick.view`, built field by field from `inhabitant.VIEW_KEYS`: `tick, place, route, pos, activity,
  asleep, hunger, food, coin, plan` (activity, start_h, end_h), `recent, present` (id, name, role, kin,
  has_food, spare: food beyond the one they keep, pos), `seen` (space-1, below), `kin` (id, name, home), `market_food` (at the market only), `occasion` (why, who,
  text), `offer` and `cooldown_until`. `offer` maps each action a deliberation would be offered from
  here to the people it may name (empty for non-person actions). The engine checks again when the act
  applies, so an act can still get `"not offered"`. A field added later needs a spec line.
  With things-1, in a world that has things: `things` lists every fixture (a map feature, always drawn) and
  what else lies in sight, each `{id, kind, pos}` with `reach: true` when it is on the body's tile or the
  next one and `yours: true` for a fixture that is the body's to use. A thing inside a place shows only to a
  body in that place or beside it; one in the open, within 6 tiles. `carried` lists what is in the body's
  hands, `{id, kind}`. `offer` gains `take`, `use` and `drop` (the ids of the things each may name) and
  `hand` (who is in reach and awake, while something is carried). A world without things has none of these.
  With economy-1, in a world that has goods: `goods` is the body's count of each of the world's goods,
  `{"wood": n, "tools": n, "remedy": n}`, beside `food` and `coin`. A world without goods has no such field.
  Step 2, also only in a world that has goods: `need` lists the goods the body's trade uses and it has none of for
  today (`["tools"]`); `half_pace` is whether its work would go at half pace now (an input missing, or sick); `sick`
  is the days its sickness has left (0: well). `dosed` is whether a dose of remedy has been taken during this
  sickness. Someone in `present` or `seen` who is ill carries `sick: true`; what
  anyone else holds of the goods is never sent. `offer` gains `buy_good` (the makers in reach: `{"action":
  "buy_good", "target": id}` buys one unit of their own good at its posted price, with no answer to wait for) and
  `take_remedy` (present, with `[]`, when the body is sick, has taken none this sickness and holds one). An `offer`
  act's `give` and `want` may count goods beside food and coin (`{"tools": 2}`): nothing wanted is a gift, anything
  else is weighed by the villager's nature with a good at its posted price. `later` sides stay food and coin (until
  Engine 157, below).
  Step 3a, only in a world whose goods have a stall (`--goods --goods-stall`): `prices` is what a unit of each good
  costs today, from its maker or at the stall, `{"wood": 1, "tools": 3, "remedy": 3}` (it moves with the stall's
  stock, up to 3 above the posted `price` in `welcome.world.goods`; `buy_good` and a good's worth in an offer use it);
  `sell_prices` is what the stall pays now for one unit of each good;
  `stall` is the goods stall's stock, `{"wood": n, "tools": n, "remedy": n}`, sent only while the body stands at the
  market. Events: `good_price` `{good, price, was, stock}` when a good's price steps (the food stall's stays
  `price`), `sell_good` `{goods, coin}` when a maker's unit goes to the stall, and a `receipt` with action
  `stall_buy` `{goods, coin}` when a villager buys there. The player's own acts at the stall: `offer` gains
  `buy_at_stall` (the ids of the goods the stall holds any of) and `sell_at_stall` (the ids of the goods in the
  body's hands that the stall has room for), both only while the body stands at the market. `{"action":
  "buy_at_stall", "good": "tools"}` buys one unit at today's price; `{"action": "sell_at_stall", "good": "wood"}`
  sells one unit for one coin less than the stall will then ask for it, never more than today's price less one and
  never under one. Each is settled at once with a `receipt` `{goods, coin}` (why "bought good" / "sold good", or
  "none to sell", "no coin", "nothing to sell", "stall full", "not at market"). `good` goes on these two acts
  only; `verbs.act.good` lists the ids.
  Make work real, step 2, only in a world whose goods have the work key (`--goods --goods-work`):
  `welcome.world.sources` is the table of source kinds, `[{kind, name, label, doing, job, place, per, room, effort,
  good?, gives?, stock?, regrow?}]` (a tree gives wood and holds a stock that regrows at dawn; a field plot gives the
  farmer's food and holds none), and `welcome.world.jobs` the new trades, `[{role, place, of, pct}]`. A view gains
  `sources`, every source in the body's place or in sight, `[{id, kind, pos, room, working, stock?}]` (`working` is
  how many bodies are at it now), and `offer.work_at`, the ids of those in reach that have something left and room
  for one more. `{"action": "work_at", "source": id}` starts the body working there, whatever its trade: a `receipt`
  `{source, kind, effort}` (why "started", or "nothing there", "not in reach", "nothing left", "no room", "all
  you can carry"). While it works the view carries `work` `{source, kind, progress, of}`; a unit is done when `progress`
  reaches `of`, and the wood (a `made` event with `source`) or food (a `produce` event with `source`) lands in the
  body's hands. When work at the workplace or via `work_at` is blocked or waiting rather than running, the view omits
  `work` and sets `work_waiting` (`"busy"`, `"empty"`, or `"full"`). Progress is made only while the body stands beside the source, and the work ends with a second
  `work_at` receipt when the source runs out or the body's place there is lost. Like any order to a held body it
  lasts until the body's own mind takes the next hour; send it again to keep working. `source` goes on this act
  only; `verbs.act.source` gives the id range. A `regrew` event `{sources: {id: stock}}` is the dawn's regrowth.
  Make work real, step 3a, only in a world whose goods have the wear key too (`--goods --goods-work --goods-wear`):
  tools are no longer used up one a working day. `welcome.world.wear` is the table of goods that wear, `[{good,
  lasts, takes}]` (`lasts` units of bench work before one breaks; `takes` what one is made of, `{"wood": 1}`). A view
  of a body whose trade uses such a good and holds one gains `wear`, `{"tools": n}`: the life left in the one in
  hand, in a hundred. When it breaks the count in `goods` drops by one (a `spent` event, `on: "worn"`), `need`
  lists the good and `half_pace` is true until the body has another: it buys one as before (`buy_good`,
  `buy_at_stall`). A toolmaker's `need` lists wood when it holds too little to make one tool. The tool follows the
  work, not the body's trade: a body of any trade that does `work_at` a tree or a plot works at the bare-hand pace
  with no tool in hand and wears the one it holds (its view then carries `wear` too, and a `spent` on "worn" from
  work at a source names the `source`). `need` and `half_pace` still speak of the body's own trade.
  Make work real, step 3b, only in a world whose goods have the split key too (`--goods --goods-work --goods-wear
  --goods-split`): each trade has its own tool. `welcome.world.goods` and every view list `hoe` (a farmer's, for a
  plot) and `axe` (a woodcutter's, for a tree) in place of `tools`, each with its own row in `welcome.world.wear`;
  both are made by the toolmaker (`maker_role` "crafter" twice). `work_at` a tree is done with an axe and a plot
  with a hoe, whatever the body's trade. `buy_good` may name which of the maker's goods it buys (`{"action":
  "buy_good", "target": id, "good": "axe"}`; `offer.buy_goods` lists each maker in reach, by id, with the goods it
  makes; a good the maker doesn't make fails "not their good"); with no `good` it buys the one the body's own trade
  uses, else the first the maker has to sell; `buy_at_stall` and `sell_at_stall` name the good as before. A
  `trade_due` event's `need` and a villager's `supplier:` belief are keyed by the good's id there ("hoe"), where a
  world without the key keys them by the maker's trade ("crafter"). A client that reads goods from the welcome's
  table needs no change.
  Engine 156, the view-only progression reads (plan 01 §4.7, §5.4, §6.3; plan 03 §3.2): read from the state and the
  log as they stand, written nowhere, never in the log (a view is never hashed, and replay builds none).
  `welcome.world.year` is the year's table, `{yields, prices}` (in a world with a year), and `welcome.world.tithe`
  what the chest takes at midnight, `{rate_pct, free}` (in a world with a tithe; its `reserve` is left out). A view
  gains `tithe`, `{at, coin}` (the tick of the next midnight, and what the chest would take of the body's coin now:
  `max(0, coin - free) * rate_pct // 100`, 0 for a child or an elder), in a world with a tithe; plaza-only `chest`
  when standing at the plaza and not en route, `{coin, tithe_last?}` (the village chest's coin and, once a midnight
  has passed, last midnight's tithes); and, in a world with a year, `civic`, `{day_of_year, year_days, winter,
  days_to_winter, harvest_day}` (the day of the year from 1; whether today is a
  winter day; the days to the next one, 0 on one; whether today is the harvest day, the last with a yield before
  winter) and `household`, `{food, winter_need, sick}` (the family's
  food, 3 meals a day for each member over the year's winter days, and the ids of the family's sick). Every view
  carries `standing`, `{kept, broken, mended, signs}`: the words the body kept, broke and made good, and its latest
  8 signs, `[{event, tick, kind, word, with, family}]` (`kind` one of `kept`, `breach`, `mended`, `give_food`,
  `give_coin`; `word` `well` or `ill`; `with` the villager and `family` theirs), only from events the body took part
  in, never another's hidden regard.
  Engine 157 (E2B; plan 02 F2, F24; blueprint §2.2), the player's own acts on its body. At a field plot `offer` gains
  `work_for`, the ids of the body's family and of those it has met: `{"action": "work_at", "source": id, "for": id}`
  works the plot for that villager ("Work here, for NAME"). Its receipt carries `for`, each unit is a `produce`
  `{food, source, for}` that stays in the body's hands, and the one it is for, there and awake, notes it. No rule sells
  a held body's food (the farmer's rule did): at the market, while it holds more than that rule keeps, `offer.sell_food`
  is `[N]`, the surplus, and `{"action": "sell_food", "count": n}` sells n of it (no `count`: the N) at what the stall
  pays a farmer, a `sell` `{food}` and a `receipt` `{food, coin}` (why "sold food", or "not at market", "nothing to
  sell", "not that much"). In a world with the key `civic` and its gift, at the plaza `offer.give_chest` is `[]` while
  the body holds coin (or food, where there is a village store): `{"action": "give_chest", "count": n, "what":
  "coin"}` (1 coin by default; `"food"` for the store) is a `chest_gift` `{coin, chest}` or `{food, store}` and a
  `receipt` `{what, count}` (why "gave to the village", or "not at plaza", "no coin to give", "no food to give", "not
  offered"). `for` goes on `work_at` only, `count` on these two acts and `what` on `give_chest`. An offer's `later`
  side may count the world's goods too (`{"wood": 1}`), beside food and coin.
  Engine 157 (lane I; plan 05 Wave D G1 to G9) gives the client what those acts need. `verbs.act` gains `for`
  (`[0, n - 1]`, a villager's id; the body held is refused `bad_args`), `count` (`[1, 999]`) and `what` (`["coin",
  "food"]`), the args by the names above and on no other act, and `verbs.act.later.give` and `.want` list what a
  promised side may count (food, coin and the world's goods). A client feature-detects these keys, never the engine
  number. A say-back (`asks` entry with `action` `sayback`: the villager read the body's line as a promise and asks
  it to confirm) is listed too and carries `question`, the words it asked in; `offer.agree` and `offer.decline` name
  the asker, and the chips answer it as a typed yes or no would (`agree` makes the promise). Its `ask` event stays
  unwitnessed (the `reply` carries the question). Another villager's `reply` carries `held: "unheld"` where it did not take the line as a
  promise, and never the engine's `guard`. A held body at the market gets `food_sell`, `{keep, surplus, price}`: what
  the farmer's rule would keep back, the food over it, and what the stall pays a unit (a sale of `count` brings
  count x price coin); no other body gets it. In a world with the key `civic`, the plaza's `chest` adds `granary`
  (`{food, target}`: the village store's food and what the night's buy fills it to), `float` (the coin the chest
  keeps back) and, once a day has ended, `last_day`, `{day, tithed, watch, granary: {food, coin}, alms: {coin, food},
  upkeep, gifts: {coin, food}}`: what the chest took in and spent the day before (its midnight's tithes, the guards'
  wage it paid, the granary's buy, coin and food alms, the night's upkeep, gifts to the village), none of which is
  witnessed. `civic`, the calendar, never holds any of the chest. A guard's wage the chest paid short writes the
  guard's own failed `receipt` `{action: "watch", why: "chest short", short}`. A body's own `missed` carries
  `other` (where the one owed was as the hour passed, and what it was doing) only with `other.seen` 1, when the
  body saw them then; otherwise `other` is left out.
  Engine 158 (Wave F). Each key below is off by default and in no preset, so a world started without it sends Engine
  157's messages; a client feature-detects each by its fields, never by the engine number. With `--hearth` (the stake
  `hearth`, with `--civic` and the goods stall): `household` gains `wood` (what the family's members hold) and
  `warm_tonight` (on a winter day whether the family's hearth is lit tonight, else null). `offer.light_hearth` is `[]`
  at home on a winter day from 17:00 until the night's burn at 18:00, while the body holds wood and the hearth is not
  lit: `{"action": "light_hearth"}` burns one, a `spent` `{goods: {wood: 1}, on: "hearth", household}` citing the act
  and a `receipt` (why "lit the hearth", or "not offered", "not at home", "already lit", "no wood"). At 18:00 each
  family not lit burns a wood of a member not held, else one from the village shelf (`store_out` `{wood: 1, why:
  "hearth", household, store}`, then that `spent` with `store: 1`), else its hearth is cold (`cold` `{household,
  members}`). The chest stocks the shelf off the goods stall (a `store_in` of `wood` or `remedy` and its `coin`, with
  no `food`: the granary's are the ones that name food), a sick body whose household holds no remedy may take one
  from it (`store_out` `{remedy: 1, why: "sick", to, store}`), and with a `healer_stipend` a healer's `produce` from
  the chest carries `for: "healer"`, which is no watch's wage. In such a world the plaza's `chest.last_day` adds
  `stipend` (that pay) and `shelf` `{wood, remedy, coin}` (what the chest bought onto the shelf), which `watch` and
  `granary` leave out. With `--contracts-work hirer|for` (the contracts key `work`, with `--contracts --goods-work
  --goods-side`): `verbs.act.later` gains `work` (`{source, units, for}`, each a range) and `pay_after` (`[1]`), and
  an offer's `later` may carry `work` `{source, units, for}` (a field plot's id, 1 to 3 units, one of the hirer's
  household) and `pay_after: 1` (the coin falls due a slot after the work). On a yes the contract holds a clause of
  kind `work`, owed by the receiver: `what` is `{}`, with its `source`, `place`, `units`, `for` and `done` (the
  produce that counted toward it); the coin clause dated after it names it (`after`). A work clause's `missed`
  carries `pay_due` (when the coin dated after it falls due now) and its `breach` `pay_void` (the coin clause it
  leaves void, owed no more), both seen by the one the clause names. Kept or made good, its food is promised on in a
  contract of its own (its clause a `hand` of the food, due a slot at least the window off), to the hirer (`hirer`)
  or to whom the work was for (`for`). Engine 158 (P): a `seen` entry has `reach` for a walker stopped by the body's
  line inside the body's place, while it waits there; and a villager's line said to the body is `turn: "heard"` only
  where it answers the body's own line.
  With deal-1: `offer.offer` lists who an offer can be put to (anyone awake and in reach), and, in a world
  that has things, each `present` entry and each `seen` entry in reach carries `carries`, what is in that
  villager's hands, `[{id, kind}]` (what an offer may ask them for).
  With walk-1, `pos` is the tile the engine holds for a walked body, and `place` and `route` are both null
  while it stands in the open (`present` is then empty and `offer` holds only what needs nobody).
  With space-1 (plan/v0-contracts-spec.md, B1) every `pos` is the tile the body stands on: for someone at a
  place its slot there, a tile of that place keyed by its id, which the engine derives and never stores; for
  a walker the tile its route puts it on. `seen` lists those in sight who aren't in `present`: with the body
  or them out in the open, everyone within 6 tiles (diagonals count as one). Each is `{id, name, role, asleep,
  place, pos, route}`, with `route` as the view's own (`from, to, depart, arrive`) so a client can draw a
  walker between ticks with worldmap.position. Events
  by those in `seen` are witnessed on their tick as events by those in `present` are. Two places hide each
  other, however close their tiles.
  With reach-1 (plan/player-body-spec.md): a walker's position at time t is its route at t - 1. One of `seen`
  within a tile of the body carries `reach: true` and `asleep`: it can be spoken to and named in an act, and
  `offer` names it. The others carry neither, and nothing but `hail` is offered toward them. Every walker in
  sight at some time in the coming tick is listed, with `in: [f0, f1]` (the span of the tick it is in sight
  for, in 600ths) and `track: [[f, x, y], ...]` (the tiles it is seen on then); a client draws it along
  `track` while its clock is inside `in`, and not otherwise. One that comes into sight later in the tick has
  `route: null` and `pos` where it is first seen. `offer.hail` lists the walkers the body can call to.
  Events by someone in sight who is not at the body's place or in reach arrive cut down to what sight shows
  (`inhabitant.SIGHT`): `activity` (place, arrive, from), `arrive`, `halt`, and `said`, `reply` and `talk`
  with whom, never the words.

"Both" (an inhabitant and a god connection held by one person, gated on run.json `"divine": true`) is
not enforced yet. God scope is the dev and review tool until a game design says what divine power
costs.

## Client to server

`hello` must be the first message:
```json
{"type": "hello", "protocol": 3, "scope": "god", "since": 0}
```
`since` is the first event id the client still needs (default 0). A reattaching client passes the id
after the last event it has; the server sends the gap as backlog and then live ticks, with no event
sent twice and none skipped.

`intent`, a player verb:
```json
{"type": "intent", "id": "c1-0007", "verb": "fire", "args": {"family": 3}, "seen_tick": 210}
```
- `id`: the client's string, 1 to 64 characters, unique per world, not starting with `~` (the runner's own
  intents use that). Resending an id gets the recorded
  outcome again and never applies twice.
- `seen_tick`: the view tick the client was looking at. It's checked, not used to schedule.
- Verbs, each a player action in sim.py `_player` (god scope has all four; inhabitant scope, `act`):
  - `fire` with `{"family": int}`.
  - `possess` with `{"agent": int}`. Refused with `body_taken` while a body is held (release first).
  - `release` with `{}`. Refused with `no_body` if none is held.
  - `act` with `{"action": one of PLAYER_ACTIONS (DELIBERATE_ACTIONS plus `agree` and `decline`, which answer an ask aimed at the body; target: the asker; and `go_to`), "target": int?, "place": str?}`, on the possessed body. `place` names a place on the map (`verbs.act.place`) and goes with `go_to` alone, which takes no target (go-to-1: the body walks there and stays for an activity's time; its receipt says `heading there` or `already here` with the `arrive` tick, and a second receipt says `arrived`). Refused
    with `no_body` if none is held. Whether the act works is the engine's call, and the outcome is a
    `receipt` event citing the `act` event (plan/player-body-spec.md). The ack names the `act` event, not
    the receipt. **Every act but `say` lands the moment it arrives (time-1b):** its receipt comes at once in
    an `early` message, then its `ack`, between ticks too. It holds the body for its cost, one sim-minute
    (none for `agree`, `decline` and `walk`), and the runner stamps an act that arrives sooner than that at
    the moment the body is free, so acts sent back to back each land. One the engine still finds the body
    held for (it arrived in a tick's last sim-minute behind another) gets a failed receipt, `"busy"`.
    **`say` keeps the tick:** it is recorded as it arrives and resolved at its tick's fixed point, one line
    a tick (a second gets `"one act per tick"`), and is acked then. A `say` followed in the same tick by
    `release`, or by a `possess` of another body, gets a `"released"` receipt and never resolves; any other
    act before the release has already landed.
  - `act` with `{"action": "hail", "target": id}` (reach-1, the player's alone): calls to a villager walking by
    within sight (6 tiles) at the act's time. It costs the body nothing and carries no words. The walker stops
    where it is for 3 ticks (a `halt` event by the walker, `{pos, place, depart, arrive}`, citing the act),
    and the receipt says `hailed`; `already stopped` (ok) for one that already waits, which gains no time;
    refused `target not in sight`, or `not walking` for one at a place. A line said to it, or an act on it
    from within reach, starts its wait again. `target` is required.
  - `act` with `{"action": "take" | "drop" | "use", "thing": id}` or `{"action": "hand", "thing": id, "target":
    id}` (things-1, the player's alone, in a world started with `--things`): the body picks a thing up from
    its tile or the next one, puts down one it carries on the tile it stands on, uses one beside it, or
    hands one it carries to someone in reach and awake. Each lands at once and costs a sim-minute. A success
    is a rule event by the body (`took {thing, kind, from}`, `dropped {thing, kind, at}`, `used {thing, kind,
    food}`, `handed {thing, kind, to}`) and a receipt citing it (`took`, `dropped`, `picked`, `handed`). Using
    a fixture (the stall, your bench, your bed) is the verb done there, so its receipt is that verb's
    (`buy_food`, `work`, `rest`). Refusals: `nothing there`, `not in reach`, `can't be carried`, `hands full`,
    `already carried`, `not carried`, `no use`, `not yours`, `target not here`, `target asleep`, `target hands
    full`. `thing` goes only on these four, and `target` only on `hand`; anything else is `bad_args`.
  - `act` with `{"action": "offer", "target": id, "give": side, "want": side}` (deal-1, the player's alone): an
    offer put to a villager awake and in reach. A side is `{"food": n, "coin": n, "things": [ids]}`, each part
    optional, a count from 1 to 999, at most 8 distinct things; `{}` is the empty side, and not both may be
    empty. It lands at once and costs a sim-minute. The engine's limits refuse it with a receipt and nothing
    else (no roll, no mind call): `target not here`, `target asleep`, `not yours to offer`, `not theirs to
    give`, `nothing to spare` (food asked for that would leave them under 1), `bad terms` (they hold a grudge),
    `hands full`, `target hands full`, `too many offers` (a fourth different offer to them in a day) and
    `already traded` (these exact terms, on which they lose, were dealt on today). A gift (`want` empty) moves at once: a `deal`
    `{move: "offer", from, to, gives, gets: {}, ok: true}` by the giver and the receipt `gave`. Any other offer
    writes `offered {with, gives, gets, place}` by the player and the receipt `offered`. The villager's nature
    answers those exact terms once for the day (a `decided` chance event with its roll and limit), and on the
    next tick the villager says that answer in its own words: a `reply` with `answer` `yes` or `no`. After a
    yes the engine checks the limits again and writes one `deal` `{move: "offer", from, to, gives, gets, ok}`
    by the one who offered (`from`), citing the offer, the answer and the decision: both sides move at once,
    or `ok: false` with `why` (a limit above) when the yes can no longer be had. A no writes no deal. If the
    player has walked out of reach before the villager would answer, there is no reply: the `deal` has
    `ok: false` and `why: "gone"`, whatever the answer would have been. `give`
    and `want` go only on `offer`; on anything else, or malformed, they are `bad_args`. `verbs.act.give` and
    `verbs.act.want` list the parts a side may hold. A new verb doesn't change the protocol number (B6.1).
  - `act` with `{"action": "walk", "to": [x, y]}` (walk-1, the player's alone): the body steps toward that tile,
    x first, as far as walking speed allows since its last walk: it earns `map.walk` tiles a tick as sim-time
    passes and keeps at most one tick's walking while it stands (time-1a). A walk that asks for more is cut
    short, not refused. `to` goes with `walk` alone, takes no
    target or place, and must be a tile inside `verbs.act.to` (`[x0, y0, x1, y1]`, inclusive: the places' bounding
    box plus a margin); anything else is refused before it is logged. A walk is not the tick's one act: a walk
    and an act may share a tick, and the act is judged where the body then stands. The engine answers with a
    `moved` event citing the act, `{from, pos, place}`: `place` is the place whose rectangle holds the tile
    (the nearest anchor, then the lowest name, where two overlap), or null out in the open, where the body is
    with nobody. A sleeper's walk, or one at bedtime, gets a failed `receipt` instead ("asleep", "bedtime").
    The body stands where it stopped for a step's time (`DEFAULT_STEP_TICKS`), then its day takes over, as after
    any act. Walking out of a place answers an ask held there as declined.
    **A walk is applied the moment it arrives (time-1a)**, between ticks or at a running tick's fixed point, and
    never pulls a tick forward: its `early` message and `ack` come at once (see `early`).
    **stride-1 (a world started with `--hold-stride N`, which `--sandbox` sets at 12):** the bound is real time,
    not the tick's. The runner stamps each walk with `w`, its clock in milliseconds (the act's event carries it; a
    client never sends it), and the body earns N tiles a real second, keeps at most one second's walking while
    it stands, and is cut short past that. The world's pace and a tick that is computing don't slow it, so a
    client that draws the body at N tiles a second or less is always followed tile for tile, and the engine's
    tile is where the screen put it when the key is let go. `welcome.world.stride` is N in such a world and
    absent in any other, where a body drawn faster than `map.walk` x the pace is drawn back to the engine's tile
    once a tick's reserve is spent (joon's play of 2026-12-10: 134 of 1184 day 2 walks cut short).
  - **The time inside the tick (time-1a).** The runner stamps every `act` with `f`, how far into its tick it
    arrived in 600ths of a tick (sim-seconds): the real time since the last tick started over the pace, below
    1; 599 for an act that joins a running tick; 0 in a paused world. An act's sim-time is `tick + f/600`. A
    client never sends `f` (it is `bad_args`); the `act` event records it when it isn't 0, and batch and
    replay use the recorded value. Acts in a tick apply in order of `f`, then of arrival.

`control` (god scope only): `{"type": "control", "op": "pause" | "run" | "step" | "speed", "tps": 2.0}`.
`step` runs one tick while paused; `speed` takes `tps` between 0.01 (100 s a tick, for a person playing) and 1000.

`control` from an inhabitant, "Rest until morning" (P2-A; only when its `welcome` has `rest`):
`{"type": "control", "op": "rest"}` and `{"type": "control", "op": "wake"}`. Every other op stays god-only
(`bad_control`). It is pace only: the world runs at `welcome.rest.tps` until the next 06:00 tick
(`rest.to` of the day, 36), and nothing of it reaches `events.jsonl`, `run.json` or the state hash. A night
rested through writes the log a night waited through writes, byte for byte. A held body never sleeps (it
stays awake at home), so a client never says it slept.
- `rest` is refused with the error `cant_rest` and a `why`, checked in this order: `paused` (the world is),
  `no_body` (this connection holds none), `route` (the body is walking somewhere), `away` (not at its own
  home), `day` (the view tick's time of day is outside 21:00 to 06:00, `rest.from` to `rest.to`), `ask` (the
  view holds an open ask), `pending` (an intent of this connection waits for its tick). A `rest` while
  resting answers the same status again.
- The rest ends at dawn (the view reaches `until`), at any intent the inhabitant sends (ended before the intent
  is queued, which then lands as any act does; its `f` is stamped on the night's pace, the pace of the wait
  under way, and that wait then goes on at the world's own pace), at `wake`, when the body witnesses
  something come to it (a fire, its own `sick`, or someone's `said`, `reply`, `ask`, `offered`, `came`, `deal`,
  `talk`, `halt` or `meet` naming it), at a god's `pause`, or when the inhabitant disconnects.
- A `wake` with no rest under way says nothing.
- The sidecar records each rest as `rest` lines (`on: 1` with `until`, then `on: 0` with `why`). A reopened
  world never resumes a rest.

Two runner flags go with it: `--rest-tps N` (default 12; the night's pace is the faster of it and the world's
`tps`; 0 offers no rest, and the welcome then has no `rest`) and `--hold-until-inhabit` (the world starts paused
and runs from the first inhabitant hello it takes, for a hosted world reopened for its visitor; a god's
`pause` or `run` decides the clock from then on).

## Server to client

`welcome`, once, answering `hello`:
```json
{"type": "welcome", "protocol": 3, "engine": "16", "scope": "god",
 "world": {"seed": 1, "order": "id", "map": {...}, "population": {...}, "ticks_per_day": 144},
 "view_tick": 211, "n_events": 6012, "paused": false, "tps": 1.0, "verbs": {"fire": {"family": [0, 24]}}}
```
`verbs` gives each verb's argument ranges (here, families 0 to 24 inclusive).

`events`, the backlog, in order, in chunks: `{"type": "events", "events": [...]}`. Each event is
exactly a line of `events.jsonl` (`id, tick, kind, origin, actor, data, parents, mind`). Backlog ends
before the first `tick` message.

`tick`, after each tick runs:
```json
{"type": "tick", "tick": 211, "events": [...],
 "view": {"tick": 212, "agents": [{"id": 0, "place": "home_0", "activity": "home", "asleep": false,
          "pos": [20, -20], "route": null}, ...]}}
```
`tick` is the tick that ran, `events` are the events it emitted, `view` is the state at view tick 212.
For a walker, `place` is null and `route` is `{"from": [x, y], "to": "market", "depart": 205,
"arrive": 214}`. `pos` is the engine's own position (worldmap.position) at the view tick, in tiles.
A client interpolates between views for display only.

`ack`, an intent's outcome, sent to the client that sent it:
- `{"type": "ack", "id": "c1-0007", "status": "applied", "tick": 211, "event": 6013}`, sent only after
  the intent's player event is fsynced in `events.jsonl`. **An inhabitant's `act` is the exception (E4):**
  it is acked at its tick's fixed point, as soon as it applies and before the tick's mind calls return,
  right after an `early` message with its own events (see Durability for why that is safe).
- `{"type": "ack", "id": "c1-0007", "status": "rejected", "reason": "bad_args"}`, sent at the next tick
  boundary. A rejected intent changes nothing in the world. Reasons: `bad_message`, `bad_id`,
  `unknown_verb`, `bad_args`, `bad_seen_tick` (missing, or ahead of the view), `stale` (more than a
  day behind the view), `scope`, `inhabited`, `body_taken`, `no_body`.

`early`, to an inhabitant only (E4, Steering 2026-11-14): the events its own `act` made as it applied
mid-tick, its receipt among them, then its `ack`. That tick's `tick` message leaves these events out.
`{"type": "early", "tick": 211, "events": [...]}`. An `act` that arrives while a tick runs joins that tick
(its `act` event carries `"late": true`), unless the body's own mind is being asked (the idle hand-back),
when it waits for the next tick and is acked as usual.
Protocol 3 (time-1a): a `walk` gets its `early` and `ack` the moment it arrives, between ticks too, with
`"view"`, the inhabitant's whole view from where the body now stands (who is present and in sight there), in
the shape a `tick` message's view has: `{"type": "early", "tick": 212, "events": [act, moved], "view": {...}}`.
`tick` is the tick the events belong to, which between ticks is the one that hasn't run yet.
From time-1b every act but `say` is answered that way, with its receipt among the events and the view after
it: `{"type": "early", "tick": 212, "events": [act, receipt], "view": {...}}`. A `say` arriving between ticks
is recorded at once, resolved in its tick and acked with it, as before.

`heard`, to an inhabitant only, when the runner narrates (readable-world E2; `--narrate`): the spoken words of
something it just witnessed, sent after the tick, so it can arrive after the next `tick` message:
```json
{"type": "heard", "tick": 211, "event": 6011, "kind": "talk", "to_player": false,
 "lines": [{"who": 4, "name": "Ari Vosa", "text": "Morning. Field's dry again."}, {"who": 7, "name": "Bel Rota", "text": "Rain soon, I hope."}]}
```
`kind` is `talk` or `snub` at its place while it's awake there, `refusal` (a villager saying no to its ask), or
`visit` (a villager come to see it). `event` is the event the words are about. Its own villager never
speaks. The words are never part of the world: no event, no replay, no memory. They are kept in the run's
`narration.jsonl` with the narrator and the facts it was given.

`status`, broadcast after a control: `{"type": "status", "paused": true, "tps": 1.0, "view_tick": 212}`.
An inhabitant's welcome carries `"rest": {"from": 126, "to": 36, "tps": 12.0}` when its world offers "Rest
until morning" (above); a client shows the option only then. A rest's start is a status with
`"rest": {"until": 180}` and the night's `tps`, sent to the resting inhabitant and to the gods; its end is a
status with `"rest": null`, the world's own `tps` and `"why"`: `dawn`, `act`, `woken`, `disturbed`, `paused` or
`left`. A client that knows nothing of rest just sees a faster clock. A world held until its first inhabitant
(`--hold-until-inhabit`) sends a status with `paused: false` when that hello starts it.

`error` without a close: `bad_control` (a control the connection can't send) and `cant_rest` (with its `why`,
above). The connection stays open.

`error`, then the server closes: a first message that isn't a valid `hello`, an unknown protocol, an
unknown scope (`bad_scope`), an inhabitant hello with a bad `agent` (`bad_agent`) or for a body it can't
take (`body_taken`), a `since` past the log (`bad_since`), a missing or wrong `token` when the server was
started with `--token` (`bad_token`), or a malformed frame. A tick that raises in the engine ends the
session for every client with `engine_error`: the server never steps that world on, and exits. The
close frame repeats the reason with code 4000, since a client can drop a message that arrives just
before a close (Godot does).

## Durability
A run directory is a `persist.py` run plus one sidecar file:
- `run.json` holds the world's inputs. Its `player` list is the schedule of player actions. The live
  runner appends an accepted intent there (atomic write) before the tick it applies at, so
  `persist.resume`, `python -m asiimov.run --resume` and `replay()` all see it like a scripted `--fire`.
- `runner.jsonl` is the sidecar: wall-clock times, clients, controls, each intent's id, scope and
  outcome, and each inhabitant's `inhabit` and `leave` (the newest one decides the orphan release on
  reopen; `inhabit` is fsynced before its `possess` is scheduled). It's runner metadata and never enters `events.jsonl` or the state hash.

An intent's path is: `received` fsynced in the sidecar, then scheduled in `run.json`, then the tick
runs, then `events.jsonl` is fsynced, then `applied` in the sidecar and the ack. A kill at any point
leaves the intent applied (it's in `run.json`), rescheduled from its `received` line on reopen, or
not acknowledged at all (it never reached the sidecar, and the client resends it by id). An intent
the sidecar received is never dropped.

A clean stop (Ctrl-C) snapshots the current tick, so reopening continues at the same view tick with
every event and ack, and a client reattaches with its own `since`.

After a crash, persist resumes from the newest snapshot and re-runs the recorded tail, dropping the last
recorded tick with events (and any empty ticks after it), so the view can move back more than one tick.
A client whose `since` is past the reopened log gets `bad_since` and reloads with `since: 0`. A
player action applies at its tick's fixed point (E4): after the agent loop has built the minds' requests,
before any mind reply applies, those scheduled before the tick first, then late ones in `received` order.
Nothing it reads is a mind reply of that tick, so its event id and outcome survive the re-run and its
ack stands, the early one included (tests/test_late_act.py kills a tick after an early ack). A walk taken between
ticks (time-1a), and from time-1b any act but `say`, depends only on the state at the tick's start and the actions
before it, which `run.json` holds before its ack, so it re-runs to the same events too (tests/test_time.py). With a live LLM mind, the rest of a re-run tick can differ from what was
streamed before the crash.
