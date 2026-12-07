#!/bin/bash
# Replay-based coverage for experiment set B: each run's regular corpus is re-executed under Intel PT (kafl cov,
# 3 VMs, 3 warm-up executions per VM), reduced to per-input edge sets (results/cov_replay/<tag>.npz), then the
# bulky traces are deleted. Resumable: finished tags have results/cov_replay/<tag>.npz.
set -u
ROOT=/home/hyunjung/work/Winkernel_RL; B=$ROOT/runs/cov/b; mkdir -p $B
EX=$ROOT/kAFL/kafl/examples/windows_x86_64
RUNS="eval_long/rule/seed1 eval_long/ppo_res/seed1 eval_long/random/seed1
eval_long/rule/seed2 eval_long/ppo_res/seed2 eval_long/random/seed2
eval_long/rule/seed3 eval_long/ppo_res/seed3 eval_long/random/seed3"
for s in 1 2 3; do for a in rule random ppo ppo_res sac a2c bandit; do RUNS="$RUNS eval/main/$a/seed$s"; done; done
source $ROOT/kAFL/kafl/env.sh >/dev/null 2>&1; export WIN_VERSION=win11_22621.382
export DYNACONF_ptxed_path=/usr/local/bin/ptxed KAFL_COV_WARMUP=3 KAFL_COV_NO_REPORT=1 KAFL_COV_NO_DECODE=1 KAFL_COV_ROUNDROBIN=1
for r in $RUNS; do
  tag=$(echo $r | sed 's|eval_long/|long_|; s|eval/main/|main_|; s|/seed|_s|')
  [ -f $ROOT/results/cov_replay/$tag.npz ] && continue
  W=$ROOT/runs/$r/work; IN=$B/$tag/input; OUT=$B/$tag/out
  # keep traces of an interrupted attempt (kafl cov skips inputs whose dump already exists)
  if [ ! -d $IN/corpus/regular ]; then
    rm -rf $B/$tag; mkdir -p $IN/corpus $OUT
    ln -s $W/corpus/regular $IN/corpus/regular; ln -s $W/metadata $IN/metadata; cp $W/stats $IN/stats; cp $W/worker_stats_* $IN/
  fi
  grep -v "^qemu_extra:.*monitor" $EX/kafl.yaml > $OUT/kafl.yaml   # no shared monitor socket: with -p 3 the 2nd/3rd VM failed to bind it and died
  N=$(ls $W/corpus/regular | wc -l)
  for att in 1 2 3 4 5; do
    $ROOT/scripts/compact_mem.sh >/dev/null 2>&1
    echo "START $tag attempt=$att $(date -Is) inputs=$N have=$(ls $IN/traces 2>/dev/null | grep -c "\.bin\.lz4$")"
    L=$(date +%s)   # never reuse a workdir: dumps of earlier launches still need their page_cache + KASLR base
    (cd $OUT && exec timeout 6h kafl cov -w $OUT/work_${L}_a$att --purge --input $IN -p 3 --t-hard 2.0 --bitmap-size 262144 \
        -ip0 0xfffff80000000000-0xfffff80fffffffff --log-hprintf > $OUT/cov_${L}_a$att.log 2>&1) &
    CP=$!
    # watchdog: a VM sometimes hangs on its first execution after boot (no progress, ~1% CPU); if no new
    # dump appears for 5 min, stop this attempt; the next attempt skips the inputs already dumped
    last=-1; idle=0
    while kill -0 $CP 2>/dev/null; do
      sleep 30; c=$(ls $IN/traces 2>/dev/null | grep -c "\.bin\.lz4$")
      if [ "$c" = "$last" ]; then idle=$((idle + 30)); else idle=0; last=$c; fi
      if [ $idle -ge 300 ] && [ $(pgrep -fc "bin/kafl cov -w $OUT/work_${L}") -gt 0 ]; then
        echo "STALL $tag attempt=$att dumps=$c -> restart"
        for w in $OUT/work_${L}_a${att}_Process-*; do echo "$(date -Is) $w $(head -c 80 $w/payload_1337 2>/dev/null | grep -ao '[0-9a-f]\{8\}-[0-9a-f-]\{27\}')" >> $OUT/stall.txt; done
        for p in $(pgrep -f "bin/kafl cov -w $OUT/work_${L}"); do kill $p; done; sleep 5
        for p in $(pgrep -f "qemu-system-x86_64.*$OUT/work_${L}"); do kill $p; done
      fi
    done
    wait $CP
    T=$(ls $IN/traces 2>/dev/null | grep -c "\.bin\.lz4$")
    echo "COV $tag attempt=$att exit=$? $(date -Is) dumps=$T/$N lst=$(ls $IN/traces 2>/dev/null | grep -c lst.lz4)"
    [ $((T * 100)) -ge $((N * 99)) ] && break
  done
  for w in $OUT/work_*; do rm -rf $w/snapshot; done   # 4.3 GB each; decoding needs only page_cache + hprintf
  # decode only after the VMs are gone: 3 VMs take ~26 GB, concurrent decoding drove the host into swap
  touch $IN/decode.stop; $ROOT/scripts/replay_decode.sh $IN $IN/decode.stop > $OUT/decode.log 2>&1; echo "$(tail -1 $OUT/decode.log)"
  $ROOT/kAFL/kafl/.venv/bin/python $ROOT/scripts/replay_post.py $tag $IN $OUT || { echo "POSTFAIL $tag"; continue; }
  mkdir -p $ROOT/results/cov_replay/logs; tar czf $ROOT/results/cov_replay/logs/$tag.tgz -C $OUT $(cd $OUT && ls cov_*.log; find . -name "hprintf_*.log" | head -9) 2>/dev/null
  rm -rf $IN/traces $IN/dec_tmp $OUT/work*
  echo "DONE $tag $(date -Is)"
done
echo "ALL DONE $(date -Is)"
