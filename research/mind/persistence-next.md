# Next experiments for persistent minds

These are two independent, default-off experiments. Neither is enabled by `--living-persistence`.
Line references use the prototype at `9e4d52d` under `asiimov/`.

## A turn at a planned encounter

Dawn plans hold activity blocks (`sim.py:1528`). The person steps come from a deliberation's
goal and accepted steps (`sim.py:1995–2046`). Under wants, many occasions bypass deliberation
(`sim.py:1929`). Count eligible steps first. The five three-day stub controls produced no
person steps in `intent_set`, so ordinary stress runs alone cannot evaluate this change.

1. In `Sim._progress` (`sim.py:1749–1815`), select only a wanting actor whose current
   `_running` author is `intent` (`sim.py:1626`). Intersect `PERSON_STEPS` with instant or
   reach steps (`verbs.py:413–419`). Intercept before an instant act or at valid arrival,
   after existing guards. Leave timed avoidance alone because it has no contact point.
   Exclude player orders, rule errands, overrides and contract journeys.
2. Emit a rule trigger citing `intent_set`, carrying its id, step index, verb and target.
   Reserve that step in the event, suppress mechanical execution, and let `_maybe_turn`
   (`sim_living.py:1063`) file one request under existing caps, exchange locks and priority
   for pending promise decisions. Expire with a failure receipt at the step deadline.
   Keep `_keep_decide`, its cutoff and rule fallback intact (`contracts.py:1184–1237`).
3. Offer proceed or decline, with optional speech. At ordered commit and landing
   (`sim_living.py:1006,1180`), recheck the same step, possession, wakefulness, proximity,
   talk guard, stock and ledger. Reject stale replies before any speech or aim edit.
   Proceed executes the original verb once through its existing handler. A give still
   calls `_give(pay=True)` and `_pay` (`contracts.py:1476`). Never also call `_settle_act`.
   A held ask waits for `_settle_ask` (`sim_talk.py:1033–1045`). Preserve soft refusals
   in `_end_step` (`sim.py:1817`).
4. Extend `wants_violations` (`invariants.py:1429`) to reconstruct live steps. Reject a
   wrong author, index or target, duplicate reservations, double transfers and abandoned
   reservations. Require one terminal result, allowing a pending ask until it settles.

## A reason to initiate contact

A healthy villager can already notice a strongly felt person nearby (`sim.py:1886`,
`sim_living.py:889`). Test a specific missing case, reconnecting after a day apart.

- After all existing candidates in `_want` (`sim_living.py:832`) fail, allow an idle
  villager to consider known kin with no direct conversation for 144 ticks. Require an
  actual prior pair event from `FEEL_TALK` (`sim_living.py:662`). Use the last event tick,
  since a change of calendar day alone proves little. Never infer need, debt or location.
- Cite genesis and the last exchange. Use fixed weights (`params.py:129–131`) and integer
  pressure `min(499, belonging + extraversion // 4)`. Start with a threshold of 300.
  Break ties by lowest per-candidate `Rng.at` score keyed by actor, tick and candidate,
  then id. Cap at one initiation per actor-day and one per exchange. Consume it only on
  an emitted trigger. A decline is valid. Only a mind reply can create an aim.
- Recompute eligibility, freshness, pressure, winner and cooldowns in the checker from
  the log and pre-decision state. Reject hearsay, self-targets and missing or superseded
  parents. Keep `cause_violations` (`invariants.py:1660`) authoritative for obligations.

## Zero-cost decision test

Script real deliberations to force each eligible verb. Replace the intent, move the target,
possess the actor, interrupt with speech, run out of stock, hold an ask and settle a debt
between filing and landing. Forge parents and duplicate outcomes. For reconnecting, vary
only the last contact tick, kinship, trait threshold or an unrelated bystander.

Run control, each switch alone and both together for four days on seeds 1–5, then 17, 18
and 42 held out. For each ordering separately, require matching bytes across worker counts,
crash/resume and replay, zero invariant violations and no duplicate payments. Report
eligible and served steps, timeouts, initiations per pair, distinct partners, extra calls
and missed deadlines by seed. A run with no opportunities is inconclusive.

Model risks remain hypotheses. A 32B model may copy the suggested verb, omit an optional
aim or truncate a long answer. A stronger model can still invent motives or promise an
action in speech that the ledger never recorded. Score valid fields, speech versus actual
receipts and follow-through separately. Stub tests establish engine behavior only.
