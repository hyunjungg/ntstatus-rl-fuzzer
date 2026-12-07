#!/bin/bash
# v4: 3 PPO variants x 3 training seeds, sequential (seed-major so partial results are balanced).
ROOT=/home/hyunjung/work/Winkernel_RL
mkdir -p $ROOT/runs/train
for S in 1 2 3; do for V in ppo ppo_nostatus; do
  [ -f $ROOT/results/train/${V}_s${S}_policy.pt ] && { echo "skip ${V}_s$S (done)" >> $ROOT/runs/train/progress.log; continue; }
  echo "start ${V}_s$S $(date -Is)" >> $ROOT/runs/train/progress.log
  $ROOT/scripts/train_ppo.sh $V $S
  echo "end ${V}_s$S $(date -Is)" >> $ROOT/runs/train/progress.log
done; done
echo "ALL DONE $(date -Is)" >> $ROOT/runs/train/progress.log
