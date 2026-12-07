#!/bin/bash
# After the 12h eval: (1) PT-trace replay of seed2 corpora, (2) train A2C/DQN/SAC x3, (3) eval A2C/DQN/SAC/LinUCB x3 (3 slots).
set -u
ROOT=/home/hyunjung/work/Winkernel_RL; LOG=$ROOT/runs/after_long.log; log(){ echo "$* $(date -Is)" >> $LOG; }
VOCAB=$ROOT/results/pilot/status_vocab_train.json; POOL=$ROOT/results/pools/train_pool.json
until grep -q "LONG EVAL DONE" $ROOT/runs/eval_long/progress.log; do sleep 60; done
for A in rule ppo_res random; do
  $ROOT/scripts/cov_replay.sh $ROOT/runs/eval_long/$A/seed2 $ROOT/runs/cov/${A}_s2; log "cov $A done: $(tail -2 $ROOT/runs/cov/${A}_s2/cov.log | tr '\n' ' ')"
done
declare -A MOD=([a2c]=kafl_fuzzer.rl.learner [dqn]=kafl_fuzzer.rl.dqn_learner [sac]=kafl_fuzzer.rl.sac_learner)
for S in 1 2 3; do for A in a2c dqn sac; do
  $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
  LEARNER=${MOD[$A]} $ROOT/scripts/train_ppo.sh $A $S; log "train $A s$S done: $(tail -1 $ROOT/runs/train/${A}_s$S/run_info.txt)"
done; done
JOBS=(); for S in 1 2 3; do for A in a2c dqn sac bandit; do JOBS+=("$A $S"); done; done
run_eval(){ local A=$1 S=$2 CPU=$3 RUN=$ROOT/runs/eval/main/$1/seed$2
  case $A in
    bandit) EX=(--mutation-strategy bandit --rl-config $ROOT/configs/rl/eval_bandit.json --status-vocab $VOCAB --syscall-pool $POOL) ;;
    *) EX=(--mutation-strategy ppo --rl-config $ROOT/configs/rl/eval_$A.json --status-vocab $VOCAB --syscall-pool $POOL --policy-path $ROOT/results/train/${A}_s${S}_policy.pt) ;;
  esac
  rm -rf $RUN; mkdir -p $RUN; log "start eval $A $S cpu$CPU"
  $ROOT/scripts/run_kafl.sh $RUN $CPU $S 3 "${EX[@]}"; rm -rf $RUN/work/snapshot; touch $RUN/DONE; log "end eval $A $S"; }
slot(){ local CPU=$1; shift; for j in "$@"; do run_eval $j $CPU; done; }
$ROOT/scripts/compact_mem.sh >/dev/null 2>&1
slot 0 "${JOBS[0]}" "${JOBS[3]}" "${JOBS[6]}" "${JOBS[9]}" & sleep 60
slot 2 "${JOBS[1]}" "${JOBS[4]}" "${JOBS[7]}" "${JOBS[10]}" & sleep 60
slot 4 "${JOBS[2]}" "${JOBS[5]}" "${JOBS[8]}" "${JOBS[11]}" &
wait; log "ALGO PIPELINE DONE"
