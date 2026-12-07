#!/bin/bash
# Phase 0 pilot: default strategy, 3 seeds x HOURS, 3 VMs in parallel on physical P-cores 0,2,4.
ROOT=/home/hyunjung/work/Winkernel_RL
HOURS=${HOURS:-3}
OUT=$ROOT/runs/pilot
mkdir -p $OUT
$ROOT/scripts/compact_mem.sh | tee $OUT/compact.log
i=0
for SEED in 1 2 3; do
  CPU=$((i*2))
  $ROOT/scripts/run_kafl.sh $OUT/seed$SEED $CPU $SEED $HOURS --mutation-strategy default &
  i=$((i+1)); sleep 60   # stagger VM boots
done
wait
echo "pilot done $(date -Is)" >> $OUT/compact.log
