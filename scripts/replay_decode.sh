#!/bin/bash
# Decode PT dumps written by kafl cov (KAFL_COV_NO_DECODE=1) into per-input unique edge lists, in parallel:
#   traces/fuzz_N.bin.lz4 (+ .wd = worker workdir with page_cache) -> traces/fuzz_N.e  (sorted unique "src,dst")
# Older in-worker decodes (fuzz_N.lst.lz4) are converted too. Loops until <stopfile> exists and nothing is left.
#   replay_decode.sh <input_dir> <stopfile>
IN=$1; STOP=$2; T=$IN/traces; TMP=$IN/dec_tmp; mkdir -p $TMP
PTD=/home/hyunjung/work/Winkernel_RL/kAFL/kafl/libxdc/build/ptdump_static
export T TMP PTD
one() {
  f=$1; n=$(basename $f .bin.lz4); o=$T/$n.e
  [ -s $o ] && return
  if [ -s $T/$n.lst.lz4 ]; then lz4cat $T/$n.lst.lz4 | LC_ALL=C awk '!s[$0]++' > $o.tmp && mv $o.tmp $o; return; fi
  [ -f $f.wd ] || return
  d=$TMP/$n.bin; out=$TMP/$n.fifo
  # ptdump writes every edge occurrence (up to ~11 GB per trace): stream it through a FIFO into the dedupe
  lz4cat $f > $d && rm -f $out && mkfifo $out
  (LC_ALL=C awk '!s[$0]++' < $out > $o.tmp) & AP=$!
  timeout 1200 $PTD $(cat $f.wd)/page_cache $d $out 0xfffff80000000000 0xfffff80fffffffff >/dev/null 2>&1
  timeout 2 bash -c "exec 3>$out" 2>/dev/null   # unblock the reader if ptdump never opened the FIFO (no-op otherwise)
  wait $AP
  if [ -s $o.tmp ]; then mv $o.tmp $o; else rm -f $o.tmp; echo "DECODEFAIL $n" >> $IN/decode_fail.txt; touch $o.fail; fi
  rm -f $d $out
}
export -f one
while true; do
  last=0; [ -f $STOP ] && last=1
  ls $T/*.bin.lz4 2>/dev/null | while read f; do n=$(basename $f .bin.lz4); [ -s $T/$n.e ] || [ -f $T/$n.e.fail ] || echo $f; done \
    | xargs -r -P 12 -I{} bash -c 'one {}'
  [ $last = 1 ] && break
  sleep 30
done
echo "DECODE DONE $(ls $T/*.e 2>/dev/null | wc -l) fail=$(ls $T/*.e.fail 2>/dev/null | wc -l)"
