#!/bin/bash
# 12h evaluation: rule, random, ppo_res x seeds 1-3. One round per seed (3 arms in parallel on cpu 0/2/4).
# Retries once if a run dies before 95% of its time.
set -u
ROOT=/home/hyunjung/work/Winkernel_RL; OUT=$ROOT/runs/eval_long; H=12
VOCAB=$ROOT/results/pilot/status_vocab_train.json; POOL=$ROOT/results/pools/train_pool.json
mkdir -p $OUT; log(){ echo "$* $(date -Is)" >> $OUT/progress.log; }
job(){ local A=$1 S=$2 CPU=$3 RUN=$OUT/$1/seed$2
  case $A in
    random|rule) EX=(--mutation-strategy $A --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL) ;;
    ppo_res) EX=(--mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_ppo_res.json --status-vocab $VOCAB --syscall-pool $POOL --policy-path $ROOT/results/train/ppo_res_s${S}_policy.pt) ;;
  esac
  for TRY in 1 2; do
    rm -rf $RUN; mkdir -p $RUN; log "start $A $S cpu$CPU try$TRY"
    $ROOT/scripts/run_kafl.sh $RUN $CPU $S $H "${EX[@]}"
    SECS=$(tail -1 $RUN/work/stats.csv 2>/dev/null | cut -d';' -f1 | sed 's/^0*//')
    if [ "${SECS:-0}" -ge $((H*3600*95/100)) ]; then break; fi
    log "early-exit $A $S secs=${SECS:-0} try=$TRY"; [ $TRY = 1 ] && mv $RUN $RUN.early$(date +%s)
  done
  rm -rf $RUN/work/snapshot; touch $RUN/DONE; log "end $A $S"; }
for S in 1 2 3; do
  $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
  job rule $S 0 & sleep 60
  job random $S 2 & sleep 60
  job ppo_res $S 4 &
  wait
done
log "LONG EVAL DONE"
