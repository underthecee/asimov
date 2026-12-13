# Player promises and the typed request gap

## Evidence boundary

The handoff at `861df87:HANDOFF.md` lines 105–111 and 139–143 reports 47 of 115 pairs held, leaving 68 misses.
The paired labels and model outputs are absent from the checkout. The code identifies failure modes, but cannot
assign those 68 cases to them or establish how much each cost Qwen3-32B. The 75 development rows at
`c79144d:research/typed-promise/dev.jsonl` are a different set. Its harness explicitly excludes them from the bars.

## Failure modes on c1a0f20

- **Missing actions.** A typed line defaults to asking for one food. The buy path considers one food at the
  stall price. A keyed offer has its own give and want sides. A request such as “can you bring me some eggs
  tomorrow” (A15 row 25) needs a future request, which neither typed move can carry.
  See [moves and decisions](../../../asiimov/sim_talk.py#L97) and [offer records](../../../asiimov/acts.py#L196).
- **Routing and vetoes.** A standing ask selects yes/no instead of hands. Otherwise hands only acts on a current,
  non-repayment gift of food or coin. “Tells” and “other” suppress the food hearing. A correct reading can still
  meet a refusal or an inventory limit. Count request recognition separately from execution.
  See [typed routing](../../../asiimov/sim_typed.py#L168) and [answer choices](../../../asiimov/sim.py#L791).
- **Promise boundaries.** Parked A15 checks actor, recipient, item, count, place and time and requires an explicit
  negative condition veto (`c79144d:asiimov/sim_typed.py`, lines 150–180). Its rows 47 and 69 distinguish “I'll
  come by” from “I'll come by later”. Rows 40, 55 and 70 exclude third parties, conditions and repayment.
  A15 already tried a second call. Splitting calls alone guarantees no improvement.
- **Valid JSON can still be wrong.** [Interpret](../../../asiimov/interpret.py#L116) requires ten fields even for
  chat. A single act must carry speaker roles, time, place, count, certainty and answer status. A swapped actor
  changes who owes. A visit read as a meeting changes who must travel. Counts 12, 15 and 20 on A15 rows 60–62
  cannot be expressed by the 1–9/all enum. A16's parser checks field membership. It cannot infer that a valid
  value is wrong. [R3](../../../asiimov/sim_twoway.py#L54) only drops unsupported slots. It cannot restore an
  omitted hour or correct intent, quantity or role. The [post hoc evidence](../../../asiimov/lexicon.py#L13)
  concerns spent rows. The [scorer](../anchor/measure_twoway.py#L65) expects external raw files.
- **Speech precedes booking.** In the key-off regression, the body speaks at tick 73, receives a reply at 74
  and owes coin at 75. [Landing](../../../asiimov/sim_interpret.py#L129) waits for a two-way player read at its
  due tick. A shadow reply may time out. [R4](../../../asiimov/contracts.py#L2278) says back a villager's
  already-booked word. It gives the player no veto over the player's own word.

## Implementation choices

| Choice | What it buys | Cost or remaining failure |
| --- | --- | --- |
| Coarse intent, then four slots | A gate selects role and act. A specialized reader extracts item, count, place and time. Measure each stage independently. | Missed intents never reach extraction. Positive cases take two sequential reads. Time must still encode both day and hour. |
| Draft and confirm | A wrong proposal can be declined before any debt. The player sees the actual resolved terms. | One more player turn. A false yes is still possible. Missed promises stay missed. |
| Same-tick reading | The first reply can use the checked reading. | The slowest reading can delay the tick. Immediate unilateral booking would still trust any false positive. |

The prototype combines the last two. Setting `LAND_TICKS = 0` alone would miss the same commit because
[Sim._commit](../../../asiimov/sim.py#L1071) collects due shadows before applying player speech. The opt-in path
dispatches player readings with typed decisions and commits them in the ordinary ordered interpretation pass.
Run a new live world with `--typed --typed-answers --contracts --interpret --twoway --sayback`. The key stays out
of the sandbox preset. A draft expires at the earlier of six ticks and its due tick. Its yes/no prompt is new.
Neither this prompt nor the [act adapter](../../../asiimov/acts.py#L145) has passed a new blind model read.
The adapter is available to decision callers. The parked reader has no new authority over asks or gifts.
