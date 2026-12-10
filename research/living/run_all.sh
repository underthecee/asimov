#!/bin/bash
# Every arm and seed side by side, one process each, against a hosted OpenAI-compatible server (tier 1).
#   bash research/living/run_all.sh OUT "D0 D1 D2 D3 D4 ALL" "17 18" [extra world.py args]
# Needs OPENROUTER_API_KEY. Each world stops itself past --max-usd (default 0.45).
set -uo pipefail
OUT=$1; ARMS=$2; SEEDS=$3; shift 3
T=$(cd "$(dirname "$0")" && pwd); mkdir -p "$OUT"
for arm in $ARMS; do for s in $SEEDS; do
  [ -e "$OUT/$arm-s$s/summary.json" ] && continue
  rm -rf "$OUT/$arm-s$s"
  python3 "$T/world.py" --arm "$arm" --seed "$s" --out "$OUT/$arm-s$s" --mind llm --url https://openrouter.ai/api \
    --model qwen/qwen3-32b "$@" > "$OUT/$arm-s$s.log" 2>&1 &
done; done
wait
python3 "$T/metrics.py" "$OUT" --md "$OUT/table.md"
