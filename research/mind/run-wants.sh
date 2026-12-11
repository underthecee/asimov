#!/bin/bash
# mind-wants (Core 1, 2026-12-11): check 1 on worlds whose villagers all live under triggers "wants", with the tool
# c1_ledger-v4-7-wants (research/mind/make_tool.py over v4-7 692e27cd). The standing runner's worlds and players
# (run-v47-standing4.sh), the living stake's triggers set to "wants" instead of "both".
# Usage: [T=tool] [SETS="wall wtarget"] [JOBS=...] [STAKE2=K=V] bash run-wants.sh CHECKOUT OUTDIR
#   STAKE2: one more --stake for every world (Phase 4 step 1: STAKE2=cause=1, the contracts key `cause`)
#   STAKE3: and another (remembered days: STAKE3=memory_days=true, the `memory` stake's `days`)
#   wall      check-sandbox-v4-7.py: every key the preset leaves off on, the walking player, planning fake minds
#             (WALL=check-sandbox-v4-7b.py, v4-8's `all` world: the player also asks villagers to come)
#   wtarget   check-sandbox-v4-4-target.py: --sandbox as it ships plus the living stake, the walking player
#   wall/mutate  the self-test on wall's small worlds (stub and fake minds): every plant caught
# Bar: every class 0, every replay identical, 0 invariant breaches, every plant family caught.
CO=$1; O=$2
T=${T:-/mnt/project-files/results/tools/c1-ledger/c1_ledger-v4-7-wants.py}
SETS=${SETS:-wall wtarget}
D=/mnt/project-files/research/economy1/play
L='living={"who": 0, "triggers": "wants"}'
mkdir -p $O
for s in $SETS; do mkdir -p $O/$s; done
echo "start $(date -u +%H:%M:%S) $(git -C $CO rev-parse --short HEAD) tool $(sha256sum $T | cut -c1-8) sets $SETS${STAKE2:+ stake $STAKE2}${STAKE3:+ stake $STAKE3}" > $O/done.log
job() {
  set="$1"; name="$2"; shift 2
  case "$set" in
    wall) P=$D/${WALL:-check-sandbox-v4-7.py};;
    wtarget) P=$D/check-sandbox-v4-4-target.py;;
  esac
  python3 -I $T --checkout $CO --pre70 $P --out $O/$set/$name "$@" --stake "$L" ${STAKE2:+--stake "$STAKE2"} ${STAKE3:+--stake "$STAKE3"} > $O/$set/$name.log 2>&1
  echo "$set/$name exit $? $(date -u +%H:%M:%S)" >> $O/done.log
}
export -f job; export CO O T D L WALL STAKE2 STAKE3
if [ -n "$JOBS" ]; then
  printf '%s\n' "$JOBS" > $O/jobs.txt
else
  {
    for s in $SETS; do
      [ "$s" = wall ] && printf '%s\n' "wall mutate --seeds 3 4 --agents 25 --days 6 --minds stub fake --arms fly --mutate 3"
      printf '%s\n' "$s s12 --seeds 1 2" "$s s34 --seeds 3 4" "$s small34 --seeds 3 4 --agents 25 --days 6"
    done
  } > $O/jobs.txt
fi
xargs -P 4 -L 1 bash -c 'job "$@"' _ < $O/jobs.txt
echo "all done $(date -u +%H:%M:%S)" >> $O/done.log
