#!/bin/bash
ROOT=/home/hyunjung/work/Winkernel_RL
until grep -q "ALL DONE" $ROOT/runs/train/progress.log 2>/dev/null; do sleep 30; done
sleep 20; pkill -9 -f "[q]emu-system-x86_64.*runs/train"; sleep 5
for v in ppo ppo_nostatus; do for s in 1 2 3; do [ -f $ROOT/results/train/${v}_s${s}_policy.pt ] || { echo "missing $v policy" > $ROOT/runs/eval_blocked.txt; exit 1; }; done; done
$ROOT/scripts/eval_all.sh
