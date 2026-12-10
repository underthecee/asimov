# Living-agent harness (research, not for merge, no engine number)

Spec: `plan/research-specs/living-agent-spec.md` in the shared folder. The layer is `asiimov/living.py`
(`LivingSim(Sim)`; `sim.py` is untouched, so a world without the `living` stake is main's, engine 95).

    python3 research/living/world.py --arm ALL --seed 17 --out runs/living/ALL-s17          # tier 0, stub minds, $0
    python3 research/living/world.py --arm ALL --seed 17 --out DIR --fake                   # the model client path, $0
    bash research/living/run_all.sh OUT "D0 D1 D2 D3 D4 ALL" "17 18"                        # tier 1, hosted Qwen3-32B
    python3 research/living/metrics.py OUT                                                  # the table against D0

## Arms (configs, not branches)

The `living` stake in genesis: `self`, `appraise`, `triggers` (`none|self|clock`), `reflect`, `stream`, `decide`,
`who` (`all` or ids), and caps. `world.py` names the arms: D0 (no stake), D1 stream+reflect, D2 appraise,
D3 triggers self, D3c triggers clock, D4 self+reflect, ALL, and `ALL-<part>` with one part off.
Every arm runs the same world (the `--sandbox` preset), seed and scripted person, so D0 is each arm's twin.

## The one log format

Each run directory holds:

**`world/events.jsonl`**: the engine's event log, one JSON object a line:
`{"id", "tick", "kind", "origin": rule|chance|mind|player, "actor": villager id or null, "data", "parents": [event ids], "mind"}`.
144 ticks a day (10 minutes each). It replays byte for byte with no model (`asiimov.living.replay`). The layer adds:

| kind | actor | data | meaning |
|---|---|---|---|
| `mind_turn` | villager | `{kind:"turn"}`, `mind.raw_output` = `{thought, say_to, say, action, target[, note][, wait_for, wait_who, wait_do]}` | a turn nobody asked for (or its answer to a villager's line) |
| `mind_appraise` | villager | `{kind, attempt:11}`, raw = `{feeling, about, strength, because, ...}` | what just landed on it, appraised |
| `mind_dawn` | villager | `{kind, attempt:12}`, raw = `{waits:[{for, who, do}]}` | the moments it wants a turn at today |
| `mind_night` | villager | `{kind, attempt:13}`, raw = `{self, insights}` | the nightly rewrite |
| `life` | villager | any of `note`, `wait`, `waits`, `feeling`, `self`, `insights`, `faded`, `lapsed` | every write to its private state; parent = the mind event |
| `trigger` | villager | `{when: see|noon|dusk|hungry|free, who, do, set}` | a moment it set has come; the next `mind_turn` is its turn |
| `spoke` | speaker | `{to, text, place, depth[, re]}` | a villager's own line to someone here (`to` may be the person's body); `depth` 0 opens an exchange |
| `receipt` | villager | `{action, ok, why}` with parent `mind_turn` | what the engine did with the turn's action (settled or refused) |

A second brain's answer is a `mind_turn` whose `mind.model` starts `brain:`.

**`calls.jsonl`**: every mind call, one line: `{tick, agent, kind, attempt, prompt_hash, prompt, view, raw_output, model,
finish_reason, latency_s, posts:[{pt, ct, cost, provider}]}`. `prompt_hash` joins it to the `mind_*` event. This is the
record to re-ask from and to train on. For a `turn`, the structured state is in `view`: the engine's
(`role, traits, hour, coin, food, hunger, food_price, at_market, present[{id, role, has_food, kin}], kin, recent`) and
`view.life`: `{cfg, why: spoken|arrived|trigger|beat, who, detail, depth, offer: [actions it may choose],
say_to: [names it may speak to], people: [names it may target], feelings, triggers, turns, alive}`. The chosen act is
`raw_output.action` + `target` (+ `say_to`).

**`lines.jsonl`**: the scripted person's lines as they ran: `{day, tick, role, kind, target, target_name, text, reply, after}`.
Roles: A broken promise, B gift, C news of a theft, D errand, E hostile line, F and G food asks (day 2: F a need
re-ask, G a direct order), H trade, K1 to K3 controls.

**`summary.json`**: arm, stake, seed, the cast (`player`, `roles`), counts, and `replay` (true if the log replayed).

## Second-brain hook

`living.BrainMind(inner, brain, name, threshold)`: `brain(req) -> (reply dict, confidence) | None` answers a `turn` in
the big model's place when confident. `world.py --brain quiet` runs a stand-in rule to show the path.

## A play world

`play.py` is `asiimov.live` with the layer under it, for a person to play:

    python research/living/play.py --living D23 --living-who 5 --sandbox --out runs/living-play --seed 17 \
        --mind llm --llm-url URL --llm-model MODEL [any other asiimov.live flag]

`--living-who N` gives the layer to N working adults of N households, picked by the seed, and prints their names at
start. A villager's own line (`spoke` in the log) reaches a client in the shape of a line said aloud (`voiced`), which
the Godot client already draws ("X tells you: ..."), so the client needs no change. A villager that speaks to the
player's body stands there for the listening hold (3 ticks), so the player can answer; the tier-1 worlds of
2026-12-10 ran before that hold. The same `--out` reopens the world with what it was started with.
