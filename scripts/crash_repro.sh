#!/bin/bash
# crash_repro.sh <run_dir_with_inputs/> [rounds via env]   — replay inputs in a fresh Nyx VM (1 VM, cpu 0)
ROOT=/home/hyunjung/work/Winkernel_RL; D=$(realpath $1)
EX=$ROOT/kAFL/kafl/examples/windows_x86_64
source $ROOT/kAFL/kafl/env.sh >/dev/null 2>&1; export WIN_VERSION=win11_22621.382
sed "s|unix:/tmp/monitor.sock|unix:$D/monitor.sock|" $EX/kafl.yaml > $D/kafl.yaml
cd $D
taskset -c ${CPU:-0} kafl debug -w $D/work --purge --action ntstatus-verify --input $D/inputs --bitmap-size 262144 \
  > $D/repro.log 2>&1
echo "exit $?" >> $D/repro.log
