#!/bin/bash
# check 1's body-switch set (Steering 2026-12-12 00:58Z, 01:00Z and 01:31Z, plan/three-cores-steering.md): the worlds of
# check-sandbox-v4-7f.py (e1178e7a = standing/v4/build/make_script47f.py on v4-7c 78c63cdb), whose player takes other
# bodies: a villager that owes a come with a place before its hour (then, by turns, walks it there or keeps v4-7c's
# ways) and every 8 hours a villager that owes or is owed an open clause. Stakes: the living stake's triggers "wants"
# and row aim_on, and the contracts key `cause`. small34 + mutate34, about 6 min alone on 4 cores.
# Usage: [T=tool] bash run-switch4.sh CHECKOUT OUTDIR   (start it with `bash`: the shared folder drops exec bits)
#   T defaults to the switch fold on the standing tool, c1_ledger-v4-12-apart-aimon-switch.py (ba3af277 =
#   standing/v4/build/switch_fold.py on 4067513c); on #257's tool use c1_ledger-v4-12-apart-aimon-comes-switch.py.
# Bar (Steering 01:31Z): the set becomes standing once the held-come fix and the bring fix land and it reads 0: every
# class 0, every replay identical, 0 invariant breaches. Until then each row's goods_sent splits its breaches into
# switch:inv:known (a come kept alone by standing at its place on a body the player holds) and switch:inv:other:<text>,
# and a released body's broken two-way promise in its own acts worded without its hour or home (own_acts.py's
# plan_words; given to say-back's PR) is exempt by name: note/no_cause, own/not_shown, own_act_missing/missing on such
# lines only. Anything else blocks as usual.
CO=$1; O=$2
T=${T:-/mnt/project-files/results/tools/c1-ledger/c1_ledger-v4-12-apart-aimon-switch.py}
P=/mnt/project-files/research/economy1/play/check-sandbox-v4-7f.py
LA='living={"who": 0, "triggers": "wants", "aim_on": true}'
mkdir -p $O/switch
grep -q -- '--living-aim-on' $CO/asiimov/live.py && grep -q -- '--contracts-cause' $CO/asiimov/live.py \
  || { echo "switch skipped: no living row aim_on or contracts key cause in the checkout" > $O/done.log; exit 0; }
echo "start $(date -u +%H:%M:%S) $(git -C $CO rev-parse --short HEAD) tool $(sha256sum $T | cut -c1-8) player $(sha256sum $P | cut -c1-8) sets switch" > $O/done.log
python3 -I $T --checkout $CO --pre70 $P --out $O/switch/small34 --seeds 3 4 --agents 25 --days 6 --stake "$LA" --stake cause=1 \
  > $O/switch/small34.log 2>&1 && echo "switch/small34 exit 0 $(date -u +%H:%M:%S)" >> $O/done.log \
  || echo "switch/small34 exit $? $(date -u +%H:%M:%S)" >> $O/done.log &
python3 -I $T --checkout $CO --pre70 $P --out $O/switch/mutate34 --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly \
  --mutate 3 --stake "$LA" --stake cause=1 > $O/switch/mutate34.log 2>&1 && echo "switch/mutate34 exit 0 $(date -u +%H:%M:%S)" >> $O/done.log \
  || echo "switch/mutate34 exit $? $(date -u +%H:%M:%S)" >> $O/done.log &
wait
echo "all done $(date -u +%H:%M:%S)" >> $O/done.log
