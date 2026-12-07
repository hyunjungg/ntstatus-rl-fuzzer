#!/bin/bash
# Re-run evals that failed at VM boot (ToPA allocation failure = host memory fragmentation) on the cpu4 slot,
# after its queue (bandit s3) finishes. Compact memory before each try; retry up to 3 times.
ROOT=/home/hyunjung/work/Winkernel_RL; LOG=$ROOT/runs/after_long.log; log(){ echo "$* $(date -Is)" >> $LOG; }
VOCAB=$ROOT/results/pilot/status_vocab_train.json; POOL=$ROOT/results/pools/train_pool.json
until [ -f $ROOT/runs/eval/main/bandit/seed3/DONE ]; do sleep 60; done
for J in "sac 1" "dqn 2" "a2c 3"; do set -- $J; A=$1; S=$2; RUN=$ROOT/runs/eval/main/$A/seed$S
  for TRY in 1 2 3; do
    rm -rf $RUN; mkdir -p $RUN; $ROOT/scripts/compact_mem.sh >/dev/null 2>&1; log "start eval(rerun) $A $S cpu4 try$TRY"
    $ROOT/scripts/run_kafl.sh $RUN 4 $S 3 --mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL --policy-path $ROOT/results/train/${A}_s${S}_policy.pt
    SECS=$(tail -1 $RUN/work/stats.csv 2>/dev/null | cut -d';' -f1 | sed 's/^0*//'); [ "${SECS:-0}" -ge 10260 ] && break
    log "early-exit(rerun) $A $S secs=${SECS:-0}"
  done
  rm -rf $RUN/work/snapshot; touch $RUN/DONE; log "end eval(rerun) $A $S"
done
log "RERUN EVALS DONE"
