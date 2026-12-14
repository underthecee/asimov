---
name: world-first-check
description: Checks whether Asiimov work still improves the world players inhabit. Activates between iterations or PRs, after architecture or guardrail work, or when plans narrow to self-invented edge cases at the expense of real play.
---

# World first

Keep guardrails that protect real play, replay, and the ledger. Watch for the
B01 → B12 pattern where each fix suggests a narrower hypothetical failure.
Players wait while tested features sit switched off.

## Five drift signals

Review the last 3–5 commits and open tasks. Look for concrete evidence of drift.

1. Two or more consecutive PRs changed nothing players can see and measured
   nothing with a real model.
2. A tested capability still sits behind a default-off flag, unmeasured.
3. Most tests grade new internal rules against synthetic helpers, with little
   evidence from play or live runs.
4. A corner case imagined while reading code displaced a pending live read
   or playthrough.
5. New wrappers or abstractions keep the old paths alive alongside them.

## Before opening the next PR

1. What specific moment for a player or villager does this change or unlock?
2. Did someone observe this failure in a live run or real play, or did we
   imagine it while reading code?
3. What is the smallest honest live read, playthrough, or switch flip that
   would tell us whether we need more scaffolding?

## When you spot drift

Give a three-line reality check in plain English. Name the evidence and the
decision it could change.

```text
Drift spotted — [what keeps getting narrower]
Unmeasured gate — [what we still need to see in the world]
Proposed pivot — [one action and the outcome to watch for]
```

Prefer running that check, trying or retiring an unused switch, or shipping
a visible world improvement. Stay within the approved budget and scope.
