#!/bin/bash
# Phase-1 smoke run for one strategy (C2).   smoke_rl.sh <strategy> <minutes> <cpu> [seed]
# strategy: random | rule | bandit | ppo     (ppo: starts the learner after kAFL purged the workdir)
set -u
ROOT=/home/hyunjung/work/Winkernel_RL
STRAT=$1; MIN=$2; CPU=$3; SEED=${4:-1}
RUN=$ROOT/runs/smoke/$STRAT
CFG=$ROOT/configs/rl/smoke_$STRAT.json
VOCAB=${VOCAB:-$ROOT/results/pilot/status_vocab_train.json}
POOL=${POOL:-$ROOT/results/pools/train_pool.json}
HOURS=$(python3 -c "print(round($MIN/60, 4))")
rm -rf "$RUN"; mkdir -p "$RUN"
$ROOT/scripts/run_kafl.sh "$RUN" "$CPU" "$SEED" "$HOURS" \
    --mutation-strategy "$STRAT" --rl-config "$CFG" --status-vocab "$VOCAB" --syscall-pool "$POOL" &
KPID=$!
if [ "$STRAT" = "ppo" ]; then
  # wait until kAFL has purged and recreated the workdir, then start the learner (it writes rl/policy.pt)
  for i in $(seq 1 120); do [ -d "$RUN/work/metadata" ] && break; sleep 1; done
  sleep 3
  source $ROOT/kAFL/kafl/env.sh >/dev/null 2>&1
  python -m kafl_fuzzer.rl.learner --workdir "$RUN/work" --rl-config "$CFG" --vocab "$VOCAB" \
      > "$RUN/learner.log" 2>&1 &
  LPID=$!
fi
wait $KPID
[ "$STRAT" = "ppo" ] && { sleep 10; kill $LPID 2>/dev/null; }
echo "smoke $STRAT done $(date -Is)" >> "$RUN/run_info.txt"
