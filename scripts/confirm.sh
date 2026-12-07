#!/bin/bash
# Confirmatory run (research log 11-30): pick candidate by mean 3-seed AUC among learned arms, train seeds 4-6 if needed, eval candidate/rule/random on seeds 4-6.
set -u
ROOT=/home/hyunjung/work/Winkernel_RL; LOG=$ROOT/runs/confirm.log; log(){ echo "$* $(date -Is)" >> $LOG; }
VOCAB=$ROOT/results/pilot/status_vocab_train.json; POOL=$ROOT/results/pools/train_pool.json; PY=$ROOT/kAFL/kafl/.venv/bin/python3
until grep -q "ALGO PIPELINE DONE" $ROOT/runs/after_long.log && grep -q "RERUN EVALS DONE" $ROOT/runs/after_long.log; do sleep 60; done
C=$($PY - <<'PY'
import numpy as np, os
E="/home/hyunjung/work/Winkernel_RL/runs/eval/main"; H=3*3600; best=None
for a in ["ppo","ppo_res","a2c","dqn","sac","bandit"]:
    v=[]
    for s in (1,2,3):
        t=[];e=[]
        for l in open(f"{E}/{a}/seed{s}/work/stats.csv"):
            if l[0]=='#': continue
            x=l.split(';'); t.append(float(x[0])); e.append(float(x[12]))
        g=np.linspace(0,H,1081); v.append(np.trapezoid(np.interp(g,t,e,left=0),g)/H)
    m=float(np.mean(v)); print(a,round(m),file=open("/home/hyunjung/work/Winkernel_RL/runs/confirm_select.txt","a"))
    if best is None or m>best[1]: best=(a,m)
print(best[0])
PY
)
log "candidate=$C (see runs/confirm_select.txt)"
declare -A MOD=([ppo]=kafl_fuzzer.rl.learner [ppo_res]=kafl_fuzzer.rl.learner [a2c]=kafl_fuzzer.rl.learner [dqn]=kafl_fuzzer.rl.dqn_learner [sac]=kafl_fuzzer.rl.sac_learner)
if [ "$C" != bandit ]; then for S in 4 5 6; do $ROOT/scripts/compact_mem.sh >/dev/null 2>&1; LEARNER=${MOD[$C]} $ROOT/scripts/train_ppo.sh $C $S; log "train $C s$S done"; done; fi
ev(){ local A=$1 S=$2 CPU=$3 RUN=$ROOT/runs/eval/confirm/$1/seed$2
  case $A in
    rule|random) EX=(--mutation-strategy $A --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL) ;;
    bandit) EX=(--mutation-strategy bandit --rl-config $ROOT/configs/rl/eval_bandit.json --status-vocab $VOCAB --syscall-pool $POOL) ;;
    *) EX=(--mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL --policy-path $ROOT/results/train/${A}_s${S}_policy.pt) ;;
  esac
  for TRY in 1 2 3; do rm -rf $RUN; mkdir -p $RUN; $ROOT/scripts/compact_mem.sh >/dev/null 2>&1; log "start $A $S cpu$CPU try$TRY"
    $ROOT/scripts/run_kafl.sh $RUN $CPU $S 3 "${EX[@]}"
    SECS=$(tail -1 $RUN/work/stats.csv 2>/dev/null | cut -d';' -f1 | sed 's/^0*//'); [ "${SECS:-0}" -ge 10260 ] && break; log "early-exit $A $S secs=${SECS:-0}"; done
  rm -rf $RUN/work/snapshot; touch $RUN/DONE; log "end $A $S"; }
for S in 4 5 6; do ev $C $S 0 & sleep 90; ev rule $S 2 & sleep 90; ev random $S 4 & wait; done
log "CONFIRM DONE"
