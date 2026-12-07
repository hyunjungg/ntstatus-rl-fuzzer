#!/bin/bash
# Train one PPO variant to a fixed TOTAL_STEPS (same steps/hparams/seed for all variants).
#   train_ppo.sh <variant> <seed>     variant: ppo | ppo_g0 | ppo_nostatus
# 3 workers = 3 VMs pinned to physical P-cores 0,2,4; learner on cores 6-11.
set -u
ROOT=/home/hyunjung/work/Winkernel_RL
VAR=$1; SEED=${2:-1}
RUN=$ROOT/runs/train/${VAR}_s$SEED
CFG0=$ROOT/configs/rl/train_$VAR.json
VOCAB=$ROOT/results/pilot/status_vocab_train.json
POOL=$ROOT/results/pools/train_pool.json
EX=$ROOT/kAFL/kafl/examples/windows_x86_64
TYPE_JSON=$EX/type/22h2.22621.382_Types_26_Apr_v5.json
rm -rf "$RUN"; mkdir -p "$RUN"
CFG=$RUN/cfg.json
python3 -c "import json,sys;c=json.load(open('$CFG0'));c['seed']=$SEED;json.dump(c,open('$CFG','w'),indent=1)"
source $ROOT/kAFL/kafl/env.sh >/dev/null 2>&1
export WIN_VERSION=win11_22621.382
$ROOT/scripts/compact_mem.sh > "$RUN/compact.log"
sed "s|unix:/tmp/monitor.sock|unix:$RUN/monitor.sock|" $EX/kafl.yaml > "$RUN/kafl.yaml"
{ echo "date: $(date -Is)"; echo "fuzzer: $(git -C $ROOT/kAFL/kafl/fuzzer rev-parse --short HEAD)"
  echo "cfg: $(cat $CFG | tr -d '\n ')"; } > "$RUN/run_info.txt"
cd "$RUN"
# 1) kAFL first (it purges the workdir), workers wait for rl/policy.pt
taskset -c 0,2,4 kafl fuzz -w "$RUN/work" --purge --type-info-path "$TYPE_JSON" --t-soft 1.0 --t-hard 2.0 \
  --seed-dir $ROOT/configs/producers/seeds_v6 --bitmap-size 262144 -p 3 --cpu-offset 0 --abort-time 24 --rand-seed "$SEED" \
  --mutation-strategy ppo --rl-config "$CFG" --status-vocab "$VOCAB" --syscall-pool "$POOL" \
  --policy-path "$RUN/work/rl/policy.pt" > "$RUN/stdout.log" 2>&1 &
KPID=$!
for i in $(seq 1 120); do [ -d "$RUN/work/metadata" ] && break; sleep 1; done
sleep 3
# 2) learner (writes policy v0, stops at total_steps)
taskset -c 6-11 python -m ${LEARNER:-kafl_fuzzer.rl.learner} --workdir "$RUN/work" --rl-config "$CFG" --vocab "$VOCAB" ${INIT_POLICY:+--init-policy $INIT_POLICY} \
  > "$RUN/learner.log" 2>&1
echo "learner exit: $? $(date -Is)" >> "$RUN/run_info.txt"
kill $KPID 2>/dev/null; sleep 10; pkill -f "kafl fuzz -w $RUN/work" 2>/dev/null; sleep 3
pkill -9 -f "qemu-system-x86_64.*$RUN" 2>/dev/null
mkdir -p $ROOT/results/train
cp "$RUN/work/rl/policy.pt" "$ROOT/results/train/${VAR}_s${SEED}_policy.pt"
cp "$RUN/work/rl/train_log.csv" "$ROOT/results/train/${VAR}_s${SEED}_train_log.csv"
echo "train $VAR done $(date -Is)" >> "$RUN/run_info.txt"
rm -rf "$RUN/work/snapshot"   # free ~4.5 GB per training run (disk filled on 11-30)
