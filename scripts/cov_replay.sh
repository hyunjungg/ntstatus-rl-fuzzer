#!/bin/bash
# Replay a finished eval corpus under kAFL PT tracing -> traces/ + edges_uniq.lst (kafl cov), 3 workers.
#   cov_replay.sh <eval_run_dir> <out_dir>
set -u
ROOT=/home/hyunjung/work/Winkernel_RL; RUN=$1; OUT=$2
EX=$ROOT/kAFL/kafl/examples/windows_x86_64
source $ROOT/kAFL/kafl/env.sh >/dev/null 2>&1; export WIN_VERSION=win11_22621.382
export DYNACONF_ptxed_path=/usr/local/bin/ptxed
mkdir -p $OUT; $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
sed "s|unix:/tmp/monitor.sock|unix:$OUT/monitor.sock|" $EX/kafl.yaml > $OUT/kafl.yaml
cd $OUT
kafl cov -w $OUT/work --purge --input $RUN -p 2 --t-hard 2.0 --bitmap-size 262144 -ip0 0xfffff80000000000-0xfffff80fffffffff --log-hprintf > $OUT/cov.log 2>&1
echo "exit $? $(date -Is)" >> $OUT/cov.log
