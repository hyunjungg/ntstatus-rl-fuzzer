#!/bin/bash
# ppo_bc pipeline: BC (round0) -> DAgger round1 collect (1 VM) -> BC retrain -> wait VMs free -> PPO finetune x3 seeds -> eval x3 seeds (parallel)
set -u
ROOT=/home/hyunjung/work/Winkernel_RL; PY=$ROOT/kAFL/kafl/.venv/bin/python3; LOG=$ROOT/runs/bc_pipeline.log
VOCAB=$ROOT/results/pilot/status_vocab_train.json; POOL=$ROOT/results/pools/train_pool.json
log(){ echo "$* $(date -Is)" >> $LOG; }
mkdir -p $ROOT/results/bc
until grep -q "^exit:" $ROOT/runs/bc_collect/s1/run_info.txt 2>/dev/null; do sleep 30; done
log "collect0 done shards=$(ls $ROOT/runs/bc_collect/s1/work/rl/bc | wc -l)"
$PY $ROOT/scripts/bc_train.py $ROOT/runs/bc_collect/s1/work/rl/bc $ROOT/results/bc/bc_r0.pt > $ROOT/results/bc/bc_r0.log 2>&1; log "bc_r0 trained: $(tail -2 $ROOT/results/bc/bc_r0.log | head -1)"
# DAgger round 1: learner acts (beta=0), rule labels
python3 -c "import json;c=json.load(open('$ROOT/configs/rl/bc_collect.json'));c.update(dagger_policy='$ROOT/results/bc/bc_r0.pt',dagger_beta=0.0);json.dump(c,open('$ROOT/configs/rl/bc_dagger1.json','w'),indent=1)"
RUN=$ROOT/runs/bc_collect/dagger1; rm -rf $RUN; mkdir -p $RUN; $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
$ROOT/scripts/run_kafl.sh $RUN 0 12 0.5 --mutation-strategy rule --rl-config $ROOT/configs/rl/bc_dagger1.json --status-vocab $VOCAB --syscall-pool $POOL
log "dagger1 collect done shards=$(ls $RUN/work/rl/bc | wc -l)"
mkdir -p $ROOT/runs/bc_collect/all; rm -f $ROOT/runs/bc_collect/all/*
for f in $ROOT/runs/bc_collect/s1/work/rl/bc/*.pt; do ln -s $f $ROOT/runs/bc_collect/all/r0_$(basename $f); done
for f in $RUN/work/rl/bc/*.pt; do ln -s $f $ROOT/runs/bc_collect/all/d1_$(basename $f); done
$PY $ROOT/scripts/bc_train.py $ROOT/runs/bc_collect/all $ROOT/results/bc/bc_r1.pt > $ROOT/results/bc/bc_r1.log 2>&1; log "bc_r1 trained: $(tail -2 $ROOT/results/bc/bc_r1.log | head -1)"
# wait for held-out eval to free all VMs
until grep -q "HELDOUT DONE" $ROOT/runs/eval/progress.log; do sleep 60; done
for S in 1 2 3; do
  $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
  INIT_POLICY=$ROOT/results/bc/bc_r1.pt $ROOT/scripts/train_ppo.sh ppo_bc $S; log "train ppo_bc s$S done"
done
for S in 1 2 3; do
  RUN=$ROOT/runs/eval/main/ppo_bc/seed$S; rm -rf $RUN; mkdir -p $RUN
  CPU=$(( (S-1)*2 )); [ $S = 1 ] || sleep 60; $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
  ( log "start eval ppo_bc $S"; $ROOT/scripts/run_kafl.sh $RUN $CPU $S 3 --mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_ppo_bc.json --status-vocab $VOCAB --syscall-pool $POOL --policy-path $ROOT/results/train/ppo_bc_s${S}_policy.pt
    rm -rf $RUN/work/snapshot; touch $RUN/DONE; log "end eval ppo_bc $S" ) &
done
wait; log "BC PIPELINE DONE"
