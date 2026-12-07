#!/bin/bash
# Per-trace unique addresses (fast, parallel): traces/*.lst.lz4 -> uniq/<name>.u
A=$1; D=/home/hyunjung/work/Winkernel_RL/runs/cov/inputs/${A}_s2; mkdir -p $D/uniq
ls $D/traces/*.lst.lz4 | xargs -P 10 -I{} sh -c 'o='$D'/uniq/$(basename {} .lst.lz4).u; [ -s $o ] || lz4cat {} | tr "," "\n" | grep -v ffffffffffffffff | awk "!s[\$0]++" > $o.tmp && mv $o.tmp $o'
echo "UNIQ $A DONE $(ls $D/uniq | wc -l)"
