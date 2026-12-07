#!/bin/bash
# Phase 3 evaluation queue: 3 concurrent runs (P-cores 0,2,4), each 3h, -p 1.
# Main: default,random,rule,ppo,ppo_g0,ppo_nostatus x seeds 1..3 (train pool). Held-out: ppo,random x 1..3 (test pool).
# Seed-major ordering so partial results stay balanced across arms.
ROOT=/home/hyunjung/work/Winkernel_RL
HOURS=${HOURS:-3}
HOURS_INT_SECS=$(python3 -c "print(int(float(${HOURS:-3})*3600))")
OUT=$ROOT/runs/eval; mkdir -p $OUT
VOCAB=$ROOT/results/pilot/status_vocab_train.json
JOBS=()
for S in 1 2 3; do for A in default random rule ppo ppo_nostatus; do JOBS+=("main $A $S"); done; done
for S in 1 2 3; do for A in ppo random; do JOBS+=("heldout $A $S"); done; done
run_job() {  # split arm seed cpu
  local SPLIT=$1 A=$2 S=$3 CPU=$4 POOL STRAT EXTRA=()
  local RUN=$OUT/$SPLIT/$A/seed$S
  [ -f "$RUN/DONE" ] && return
  [ $SPLIT = main ] && POOL=$ROOT/results/pools/train_pool.json || POOL=$ROOT/results/pools/test_pool.json
  case $A in
    default) EXTRA=(--mutation-strategy default) ;;
    random|rule) EXTRA=(--mutation-strategy $A --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL) ;;
    ppo*) EXTRA=(--mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL
                 --policy-path $ROOT/results/train/${A}_s${S}_policy.pt) ;;
  esac
  [ $A = default ] && [ $SPLIT = main ] && EXTRA+=(--syscall-pool $POOL)
  rm -rf "$RUN"; mkdir -p "$RUN"
  echo "start $SPLIT $A $S cpu$CPU $(date -Is)" >> $OUT/progress.log
  for TRY in 1 2; do
    $ROOT/scripts/run_kafl.sh "$RUN" "$CPU" "$S" "$HOURS" "${EXTRA[@]}"
    # retry once if the run died early (e.g. QEMU SIGABRT ended the only worker)
    SECS=$(tail -1 "$RUN/work/stats.csv" 2>/dev/null | cut -d';' -f1 | sed 's/^0*//')
    [ "${SECS:-0}" -ge $(( HOURS_INT_SECS * 95 / 100 )) ] && break
    echo "early-exit $SPLIT $A $S secs=${SECS:-0} try=$TRY $(date -Is)" >> $OUT/progress.log
    [ $TRY = 1 ] && { mv "$RUN" "$RUN.early$(date +%s)"; mkdir -p "$RUN"; }
  done
  rm -rf "$RUN/work/snapshot" "$RUN/work/page_cache.dump"; touch "$RUN/DONE"; echo "end $SPLIT $A $S $(date -Is)" >> $OUT/progress.log
}
$ROOT/scripts/compact_mem.sh > $OUT/compact.log
i=0
for SLOT in 0 1 2; do
  ( n=0; for J in "${JOBS[@]}"; do
      if [ $((n % 3)) -eq $SLOT ]; then set -- $J; run_job $1 $2 $3 $((SLOT*2)); fi; n=$((n+1)); done ) &
  sleep 60
done
wait; echo "EVAL ALL DONE $(date -Is)" >> $OUT/progress.log
