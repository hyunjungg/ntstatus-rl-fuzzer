#!/bin/bash
# Held-out re-run without train seeds (test pool cannot load train-pool seed programs). 2 slots (cpu2, cpu4); cpu0 is used by the rule seed2 rerun.
ROOT=/home/hyunjung/work/Winkernel_RL
until grep -q "EVAL ALL DONE" $ROOT/runs/eval/progress.log 2>/dev/null; do sleep 60; done
VOCAB=$ROOT/results/pilot/status_vocab_train.json; POOL=$ROOT/results/pools/test_pool.json
job() { local A=$1 S=$2 CPU=$3 RUN=$ROOT/runs/eval/heldout/$1/seed$2
  rm -rf $RUN; mkdir -p $RUN
  if [ $A = ppo ]; then EX=(--mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_ppo.json --status-vocab $VOCAB --syscall-pool $POOL --policy-path $ROOT/results/train/ppo_s${S}_policy.pt)
  else EX=(--mutation-strategy random --rl-config $ROOT/configs/rl/eval_random.json --status-vocab $VOCAB --syscall-pool $POOL); fi
  echo "start heldout $A $S (no seeds) cpu$CPU $(date -Is)" >> $ROOT/runs/eval/progress.log
  NO_SEEDS=1 $ROOT/scripts/run_kafl.sh $RUN $CPU $S 3 "${EX[@]}"
  rm -rf $RUN/work/snapshot; touch $RUN/DONE; echo "end heldout $A $S $(date -Is)" >> $ROOT/runs/eval/progress.log; }
( for S in 1 2 3; do job ppo $S 2; done ) &
sleep 60
( for S in 1 2 3; do job random $S 4; done ) &
wait; echo "HELDOUT DONE $(date -Is)" >> $ROOT/runs/eval/progress.log
