#!/bin/bash
ROOT=/home/hyunjung/work/Winkernel_RL
for A in rule ppo_res random; do rm -rf $ROOT/runs/cov/${A}_s2; $ROOT/scripts/cov_replay.sh $ROOT/runs/cov/inputs/${A}_s2 $ROOT/runs/cov/${A}_s2; done
echo "COV ALL DONE $(date -Is)" >> $ROOT/runs/cov/done.log
