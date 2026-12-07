#!/bin/bash
# Confirm eval only (training for seeds 4-6 already done). Candidate fixed by the selection rule: sac.
set -u
ROOT=/home/hyunjung/work/Winkernel_RL; LOG=$ROOT/runs/confirm.log; log(){ echo "$* $(date -Is)" >> $LOG; }
VOCAB=$ROOT/results/pilot/status_vocab_train.json; POOL=$ROOT/results/pools/train_pool.json; C=sac
ev(){ local A=$1 S=$2 CPU=$3 RUN=$ROOT/runs/eval/confirm/$1/seed$2
  case $A in
    rule|random) EX=(--mutation-strategy $A --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL) ;;
    *) EX=(--mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL --policy-path $ROOT/results/train/${A}_s${S}_policy.pt) ;;
  esac
  for TRY in 1 2 3; do rm -rf $RUN; mkdir -p $RUN; $ROOT/scripts/compact_mem.sh >/dev/null 2>&1; log "start $A $S cpu$CPU try$TRY"
    $ROOT/scripts/run_kafl.sh $RUN $CPU $S 3 "${EX[@]}"
    SECS=$(tail -1 $RUN/work/stats.csv 2>/dev/null | cut -d';' -f1 | sed 's/^0*//'); [ "${SECS:-0}" -ge 10260 ] && break; log "early-exit $A $S secs=${SECS:-0}"; done
  rm -rf $RUN/work/snapshot; touch $RUN/DONE; log "end $A $S"; }
log "confirm eval restart (disk-full fix)"
for S in 4 5 6; do ev $C $S 0 & sleep 90; ev rule $S 2 & sleep 90; ev random $S 4 & wait; done
log "CONFIRM DONE"
