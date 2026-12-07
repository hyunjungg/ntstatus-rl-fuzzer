#!/bin/bash
# ppo_res_st (fix: residual + status novelty) train x3 -> eval x3 parallel
set -u
ROOT=/home/hyunjung/work/Winkernel_RL; LOG=$ROOT/runs/bc_pipeline.log
VOCAB=$ROOT/results/pilot/status_vocab_train.json; POOL=$ROOT/results/pools/train_pool.json
log(){ echo "$* $(date -Is)" >> $LOG; }
for S in 1 2 3; do
  $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
  $ROOT/scripts/train_ppo.sh ppo_res_st $S; log "train ppo_res_st s$S done"
done
for S in 1 2 3; do
  RUN=$ROOT/runs/eval/main/ppo_res_st/seed$S; rm -rf $RUN; mkdir -p $RUN
  CPU=$(( (S-1)*2 )); [ $S = 1 ] || sleep 60; $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
  ( log "start eval ppo_res_st $S"; $ROOT/scripts/run_kafl.sh $RUN $CPU $S 3 --mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_ppo_res_st.json --status-vocab $VOCAB --syscall-pool $POOL --policy-path $ROOT/results/train/ppo_res_st_s${S}_policy.pt
    rm -rf $RUN/work/snapshot; touch $RUN/DONE; log "end eval ppo_res_st $S" ) &
done
wait; log "BC PIPELINE DONE"
