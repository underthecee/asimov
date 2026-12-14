#!/bin/bash
# check 1's standing sets under v4-7, FOUR sets (Steering 2026-12-11 06:45Z, plan/neon-audit-steering.md "Steering
# 06:45Z": `target` is the fourth standing set for every engine PR; `literal` retires once living is on in --sandbox),
# plus `all mutate-cover`, the self-test on the coverage worlds, where core lines carry what came of a promise (engine
# 113 on; Steering 08:36Z: the core-outcome plants must be caught). run-v44-standing4.sh with that job and v4-6 as the
# default tool. 4 jobs at a time, about 45 min for all four.
# v4-7 (two-way, #244; lesson L64): run-v46-standing4.sh with v4-7 the default tool and `all` (and its self-tests
# mutate34 and mutate-cover) on check-sandbox-v4-7.py, which turns the talk keys `interpret` and `twoway` on where the
# checkout has them and says the body's own promises (sha256 e1a48e5f).
# v4-8 (the vow gate, #246, engine 119 provisional: a villager's promise to come is read only where the player's line
# asks for one): run-v47-standing4.sh with v4-8 the default tool (v4-7 + the player's half of a meeting moved with the
# villager's missed hour) and `all` (and its self-tests mutate34 and mutate-cover) on check-sandbox-v4-7b.py, which
# asks villagers to come ("Can you come and find me later?", "Meet me in the woods at dusk.") and whose fake minds
# answer an ask with a promise or a hedged one (sha256 e486ac2b).
# v4-9 (Steering 2026-12-11 14:17Z: a higher come-ask `all` player, at least 200 booked comes in `all`):
# run-v48-standing4.sh with v4-9 the default tool (v4-8 + a broken meeting's player half falls away + a late
# belief worded by its latest mend) and `all` (and its self-tests mutate34 and mutate-cover) on
# check-sandbox-v4-7c.py, which also asks someone near every fourth hour and whose fake minds mostly promise a
# meeting tomorrow.
# v4-10 (R4, say it back; Steering 2026-12-11 14:49Z/15:15Z; lesson L64): run-v49-standing4.sh with v4-10 the default
# tool (v4-9 + a villager's line said back read against the clause it repeats, its notes, "# Lately with NAME" read
# whole, and breach-voids' `voids` where the checkout has it); the players stay as in run-v49-standing4.sh.
# v4-11 (Part B and mind-wants; Steering 2026-12-11 16:32Z, plan/three-cores-steering.md "v4-10 and v4-11"): run-v410-
# standing4.sh with v4-11 the default tool (v4-10 + Part B's rules, a villager's own give toward what it owes pays it,
# + mind-wants' rules, the living stake's triggers "wants") and two small sets of their own, each with its self-test, so
# lines no standing world says often stay read: `paid` (check-sandbox-v4-7d.py: fake living turns hand creditors what
# they owe, and some brings are three loaves or a coin) and `wants` (v4-7c's worlds under triggers "wants", the mind
# thread's wall small34), and `cause` (the same under Phase 4 step 1's contracts key `cause`, #251). `all` keeps its
# player and its bars. Steering: each core change that merges keyed off brings its own small standing job when it merges.
# v4-12 (remembered days; the mind thread's fold patches/mind-days/make_days_tool.py a377264a on v4-11; Steering 16:32Z:
# each keyed-off core change brings its own small standing job): run-v411-standing4.sh with v4-12 the default tool and
# a `days` set, v4-7c's worlds under triggers "wants" and the `memory` stake's `days` (--stake memory_days=1).
# v4-12-apart-aimon (aim_on, #254, the mind thread; it carries the ledger thread's sale-apart fix): run-v412-standing4.sh
# with the default tool c1_ledger-v4-12-apart-aimon.py (4067513c = research/mind/make_aimon_tool.py 0afd8b16 on
# c1_ledger-v4-12-apart.py 2a70a050, the quote-apart fold on v4-12) and an `aimon` set (Steering 16:32Z: each keyed-off
# core change brings its own small standing job): v4-7c's worlds under the living stake's triggers "wants" and row
# `aim_on` (small34 + mutate34; only where live.py has --living-aim-on).
# v4-12-apart-aimon-comes (aim_comes, #257, the mind thread; Steering 2026-12-12 00:04Z point 3b): run-v412-aimon-
# standing4.sh with the default tool c1_ledger-v4-12-apart-aimon-comes.py (d991e058 = patches/mind-aimcomes/
# make_aimcomes_tool.py 02039e2f on c1_ledger-v4-12-apart-aimon.py 4067513c) and an `aimcomes` set (each keyed-off core
# change brings its own small standing job): the worlds of check-sandbox-v4-7c-comes.py (4d75535d = patches/mind-aimcomes/
# make_script47c_comes.py 47e5feaf on v4-7c 78c63cdb; its fake turns see a promise to come through) under the living
# stake's triggers "wants" and row `aim_on`, which brings aim_comes (small34 + mutate34; only where sim_living.py has
# aim_comes). The `aimon` set's worlds carry the row too, from aim_comes' engine on.
# v4-12-apart-aimon-comes-switch-refgift (2026-12-12, the held-body fix's gate on; Steering 00:58Z, 01:00Z and 01:31Z,
# plan/three-cores-steering.md): run-v412-aimcomes-standing4.sh with the default tool
# c1_ledger-v4-12-apart-aimon-comes-switch-refgift.py (0555c461 = research/ledger-core/failed-give/make_refgift_tool.py
# cd966520 on c1_ledger-v4-12-apart-aimon-comes-switch.py 85d2f97a = standing/v4/build/switch_fold.py on d991e058; its
# code is that of switch_fold.py on the refused-gift tool 19eccaf1) and an eleventh set `switch`: the worlds of
# check-sandbox-v4-7f.py (e1178e7a = standing/v4/build/make_script47f.py on v4-7c), whose player takes other bodies,
# under the stake of `aimon` and the contracts key `cause` (small34 + mutate34; only where live.py has --living-aim-on
# and --contracts-cause). In `switch` alone, until say-back's PR (two-way step 2), a released body's broken two-way
# promise in its own acts worded without its hour or home (own_acts.py's plan_words) is exempt by name:
# note/no_cause, own/not_shown and own_act_missing/missing, each on such a line only (read their samples). Any other
# class above 0 and any invariant breach blocks, as in every other set.
# v4-12-apart-aimon-comes-switch-refgift-today (2026-12-12, if 3a #261 merges before the held-body fix): this runner
# with the default tool c1_ledger-v4-12-apart-aimon-comes-switch-refgift-today.py (164d3137 =
# standing/v4/build/make_today_tool.py d279fc4a on 0555c461) and a twelfth set `today` (v4-7c's worlds under the
# living stake's triggers "wants" and the `memory` stake's row `today`; small34 + mutate34; only where live.py has
# --memory-today), as the mind thread's run-v412-today-standing4.sh has it.
# v5 checks launcher flags through --help and uses the matching v5 world scripts.
# Usage: [T=tool] [SETS="all literal buy target paid wants cause days aimon aimcomes switch today"] bash run-v412-switch-today-standing4-v5.sh CHECKOUT OUTDIR
#   (start it with `bash`: the shared folder drops exec bits; SETS="target" runs the target set alone, about 14 min)
#   all          check-sandbox-v4-7-v5.py: every key the preset leaves off on (goods `side` too, where the checkout has
#                it), the walking player, the living stake, fake minds that plan (c1_plans.py's patch); bar: at least
#                100 planned promise lines read
#   literal      check-sandbox-v4-3-literal-v5.py: --sandbox as it ships, the walking player
#   buy          check-sandbox-v4-3-buy.py: --sandbox as it ships, the buy thread's player (the quotes)
#   target       check-sandbox-v4-4-target-v5.py: --sandbox as it ships plus the living stake (every villager living),
#                the walking player: the target world (Steering 06:00Z, point 1)
#   mutate34     the self-test, every key on, planning minds (runs with `all`)
#   mutate34-v43 the self-test on check-sandbox-v4-3-v5.py's worlds (no planning, no side), which hold belief/victim_other's
#                plant from engine 106 on (runs with `all`)
#   mutate-cover the self-test on `all`'s coverage worlds, the only standing worlds whose core lines carry outcomes in a
#                self-test (runs with `all`; about 10 min)
#   paid         check-sandbox-v4-7d-v5.py, every key on, the living stake, fake minds: small worlds seeds 3 to 6 and the
#                self-test on seeds 3 4 (about 3 min)
#   wants        check-sandbox-v4-7c-v5.py under the living stake's triggers "wants": small worlds seeds 3 4, every mind, and
#                the self-test (about 3 min; only where the checkout has triggers "wants", engine 120 on)
#   cause        the same with the contracts key `cause` too (Phase 4 step 1, #251; only where the checkout has the key)
#   days         the same with the `memory` stake's `days` (remembered days; only where the checkout has the stake,
#                the launcher's --memory-days)
#   aimon        the same with the living row `aim_on` (an intention ends once the debt it is about is clear; only
#                where the launcher has --living-aim-on)
#   aimcomes     check-sandbox-v4-7c-comes-v5.py's worlds, the same stake (an intention about a promise to come ends once
#                it is over; only where sim_living.py has aim_comes)
#   switch       check-sandbox-v4-7f-v5.py's worlds (the player takes other bodies), the stake of `aimon` and the
#                contracts key `cause` (only where the launcher has --living-aim-on and --contracts-cause)
#   today        v4-7c's worlds under triggers "wants" and the `memory` stake's row `today` (each own act once under its
#                own day; only where the launcher has --memory-today)
# Bar: every class 0 in every set, every replay identical, 0 invariant breaches (from engine 110 on, any breach blocks);
# in `switch`, the three classes named above on a released body's broken two-way promise only, until say-back.
CO=$1; O=$2
T=${T:-/mnt/project-files/results/tools/c1-ledger/c1_ledger-v4-12-apart-aimon-comes-switch-refgift-today.py}
SETS=${SETS:-all literal buy target paid wants cause days aimon aimcomes switch today}
D=/mnt/project-files/research/economy1/play
L='living={"who": 0, "triggers": "both"}'
LW='living={"who": 0, "triggers": "wants"}'
LA='living={"who": 0, "triggers": "wants", "aim_on": true}'
mkdir -p $O
for s in $SETS; do mkdir -p $O/$s; done
echo "start $(date -u +%H:%M:%S) $(git -C $CO rev-parse --short HEAD) tool $(sha256sum $T | cut -c1-8) sets $SETS" > $O/done.log
job() {
  set="$1"; name="$2"; shift 2
  case "$set/$name" in
    all/mutate34-v43) P=$D/check-sandbox-v4-3-v5.py; extra=(--stake "$L");;
    all/*) P=$D/check-sandbox-v4-7c-v5.py; extra=(--stake "$L");;
    literal/*) P=$D/check-sandbox-v4-3-literal-v5.py; extra=();;
    buy/*) P=$D/check-sandbox-v4-3-buy.py; extra=();;
    target/*) P=$D/check-sandbox-v4-4-target-v5.py; extra=(--stake "$L");;
    paid/*) P=$D/check-sandbox-v4-7d-v5.py; extra=(--stake "$L");;
    wants/*) P=$D/check-sandbox-v4-7c-v5.py; extra=(--stake "$LW");;
    cause/*) P=$D/check-sandbox-v4-7c-v5.py; extra=(--stake "$LW" --stake cause=1);;
    days/*) P=$D/check-sandbox-v4-7c-v5.py; extra=(--stake "$LW" --stake memory_days=1);;
    aimon/*) P=$D/check-sandbox-v4-7c-v5.py; extra=(--stake "$LA");;
    aimcomes/*) P=$D/check-sandbox-v4-7c-comes-v5.py; extra=(--stake "$LA");;
    switch/*) P=$D/check-sandbox-v4-7f-v5.py; extra=(--stake "$LA" --stake cause=1);;
    today/*) P=$D/check-sandbox-v4-7c-v5.py; extra=(--stake "$LW" --stake memory_today=1);;
  esac
  python3 -I $T --checkout $CO --pre70 $P --out $O/$set/$name "$@" "${extra[@]}" > $O/$set/$name.log 2>&1
  echo "$set/$name exit $? $(date -u +%H:%M:%S)" >> $O/done.log
}
export -f job; export CO O T D L LW LA
{
  for s in $SETS; do
    [ "$s" = all ] && printf '%s\n' "all mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3" \
                                    "all mutate34-v43 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3" \
                                    "all mutate-cover --only-cover --mutate 3"
    if [ "$s" = paid ]; then
      printf '%s\n' "paid small36 --seeds 3 4 5 6 --agents 25 --days 6 --minds fake" \
                    "paid mutate34 --seeds 3 4 --agents 25 --days 6 --minds fake --arms fly --mutate 3"
      continue
    fi
    if [ "$s" = wants ]; then
      grep -q '"wants"' $CO/asiimov/sim_living.py || { echo "wants skipped: no triggers wants in the checkout" >> $O/done.log; continue; }
      printf '%s\n' "wants small34 --seeds 3 4 --agents 25 --days 6" \
                    "wants mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3"
      continue
    fi
    if [ "$s" = cause ]; then
      (cd "$CO" && python3 -m asiimov.live --help) | grep -q -- '--contracts-cause' || { echo "cause skipped: no contracts key cause in the checkout" >> $O/done.log; continue; }
      printf '%s\n' "cause small34 --seeds 3 4 --agents 25 --days 6" \
                    "cause mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3"
      continue
    fi
    if [ "$s" = days ]; then
      (cd "$CO" && python3 -m asiimov.live --help) | grep -q -- '--memory-days' || { echo "days skipped: no memory stake days in the checkout" >> $O/done.log; continue; }
      printf '%s\n' "days small34 --seeds 3 4 --agents 25 --days 6" \
                    "days mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3"
      continue
    fi
    if [ "$s" = aimcomes ]; then
      grep -q 'aim_comes' $CO/asiimov/sim_living.py || { echo "aimcomes skipped: no living row aim_comes in the checkout" >> $O/done.log; continue; }
      printf '%s\n' "aimcomes small34 --seeds 3 4 --agents 25 --days 6" \
                    "aimcomes mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3"
      continue
    fi
    if [ "$s" = today ]; then
      (cd "$CO" && python3 -m asiimov.live --help) | grep -q -- '--memory-today' || { echo "today skipped: no memory row today in the checkout" >> $O/done.log; continue; }
      printf '%s\n' "today small34 --seeds 3 4 --agents 25 --days 6" \
                    "today mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3"
      continue
    fi
    if [ "$s" = switch ]; then
      { (cd "$CO" && python3 -m asiimov.live --help) | grep -q -- '--living-aim-on' && (cd "$CO" && python3 -m asiimov.live --help) | grep -q -- '--contracts-cause'; } \
        || { echo "switch skipped: no living row aim_on or contracts key cause in the checkout" >> $O/done.log; continue; }
      printf '%s\n' "switch small34 --seeds 3 4 --agents 25 --days 6" \
                    "switch mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3"
      continue
    fi
    if [ "$s" = aimon ]; then
      (cd "$CO" && python3 -m asiimov.live --help) | grep -q -- '--living-aim-on' || { echo "aimon skipped: no living row aim_on in the checkout" >> $O/done.log; continue; }
      printf '%s\n' "aimon small34 --seeds 3 4 --agents 25 --days 6" \
                    "aimon mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3"
      continue
    fi
    printf '%s\n' "$s s12 --seeds 1 2" "$s s34 --seeds 3 4" "$s s56 --seeds 5 6" "$s cover --only-cover" \
                  "$s small34 --seeds 3 4 --agents 25 --days 6"
  done
} > $O/jobs.txt
xargs -P 4 -L 1 bash -c 'job "$@"' _ < $O/jobs.txt
echo "all done $(date -u +%H:%M:%S)" >> $O/done.log
