#!/bin/bash
# After eval_all finishes, re-run runs that died from the pre-d286fa2 hint bug (rule seed2).
ROOT=/home/hyunjung/work/Winkernel_RL
until grep -q "EVAL ALL DONE" $ROOT/runs/eval/progress.log 2>/dev/null; do sleep 60; done
RUN=$ROOT/runs/eval/main/rule/seed2; rm -rf $RUN; mkdir -p $RUN
echo "start main rule 2 (rerun after hint fix) cpu0 $(date -Is)" >> $ROOT/runs/eval/progress.log
$ROOT/scripts/run_kafl.sh $RUN 0 2 3 --mutation-strategy rule --rl-config $ROOT/configs/rl/eval_rule.json \
  --status-vocab $ROOT/results/pilot/status_vocab_train.json --syscall-pool $ROOT/results/pools/train_pool.json
rm -rf $RUN/work/snapshot; touch $RUN/DONE
echo "end main rule 2 (rerun) $(date -Is)" >> $ROOT/runs/eval/progress.log
echo "RERUN DONE $(date -Is)" >> $ROOT/runs/eval/progress.log
