#!/bin/bash
# One kAFL run with recorded configuration.
#   run_kafl.sh <run_dir> <cpu> <seed> <hours> [extra kafl fuzz args...]
# Creates <run_dir>/{kafl.yaml,cmd.txt,env.txt,stdout.log,work/}. Uses the 22621 VM image.
set -u
RUN_DIR=$1; CPU=$2; SEED=$3; HOURS=$4; shift 4
ROOT=/home/hyunjung/work/Winkernel_RL
EX=$ROOT/kAFL/kafl/examples/windows_x86_64
TYPE_JSON=${TYPE_JSON:-$EX/type/22h2.22621.382_Types_26_Apr_v5.json}
mkdir -p "$RUN_DIR"
source $ROOT/kAFL/kafl/env.sh >/dev/null 2>&1
export WIN_VERSION=win11_22621.382
# per-run kafl.yaml: same as the shared one but with a private QEMU monitor socket
sed "s|unix:/tmp/monitor.sock|unix:$RUN_DIR/monitor.sock|" $EX/kafl.yaml > "$RUN_DIR/kafl.yaml"
CMD=(kafl fuzz -w "$RUN_DIR/work" --purge --type-info-path "$TYPE_JSON"
     --t-soft 1.0 --t-hard 2.0 --bitmap-size 262144 -p 1 --cpu-offset "$CPU"
     --abort-time "$HOURS" --rand-seed "$SEED" --status-log ${NO_SEEDS:+} $([ -z "${NO_SEEDS:-}" ] && echo --seed-dir $ROOT/configs/producers/seeds_v6) "$@")
{
  echo "date: $(date -Is)"; echo "host: $(uname -r) taint=$(cat /proc/sys/kernel/tainted)"
  echo "fuzzer: $(git -C $ROOT/kAFL/kafl/fuzzer rev-parse --short HEAD) $(git -C $ROOT/kAFL/kafl/fuzzer status --short | wc -l) dirty"
  echo "examples: $(git -C $ROOT/kAFL/kafl/examples rev-parse --short HEAD)"
  echo "type_json: $TYPE_JSON $(sha1sum < $TYPE_JSON | cut -c1-12)"
  echo "cpu: $CPU seed: $SEED hours: $HOURS"
  printf 'cmd:'; printf ' %q' "${CMD[@]}"; echo
} > "$RUN_DIR/run_info.txt"
cd "$RUN_DIR"
"${CMD[@]}" > "$RUN_DIR/stdout.log" 2>&1
echo "exit: $? at $(date -Is)" >> "$RUN_DIR/run_info.txt"
