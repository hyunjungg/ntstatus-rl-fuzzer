#!/bin/bash
# C2 smoke: 3 strategies in parallel (3 VM slots, physical P-cores 0/2/4), MIN minutes each.
# random is the spec-required C2 smoke; rule and ppo run alongside (arms per research log 2026-11-22).
ROOT=/home/hyunjung/work/Winkernel_RL
MIN=${MIN:-30}
export VOCAB=${VOCAB:-$ROOT/results/pilot/status_vocab_train.json}
export POOL=${POOL:-$ROOT/results/pools/train_pool.json}
[ -f "$VOCAB" ] || { echo "vocab $VOCAB missing (run analyze_pilot first)"; exit 1; }
mkdir -p $ROOT/runs/smoke
$ROOT/scripts/compact_mem.sh | tee $ROOT/runs/smoke/compact.log
i=0
for S in random rule ppo; do
  $ROOT/scripts/smoke_rl.sh $S $MIN $((i*2)) 1 &
  i=$((i+1)); sleep 60
done
wait
source $ROOT/kAFL/kafl/env.sh >/dev/null 2>&1
python $ROOT/scripts/summarize_run.py $ROOT/runs/smoke/random $ROOT/runs/smoke/rule $ROOT/runs/smoke/ppo \
    --out $ROOT/results/env/smoke_summary.md --json $ROOT/results/env/smoke_summary.json
python -m kafl_fuzzer.rl.analyze_episodes $ROOT/runs/smoke/random/work $ROOT/runs/smoke/rule/work $ROOT/runs/smoke/ppo/work \
    --json $ROOT/results/env/smoke_usage.json > $ROOT/results/env/smoke_usage.txt
echo "smoke done $(date -Is)" >> $ROOT/runs/smoke/compact.log
