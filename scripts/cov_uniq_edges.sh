#!/bin/bash
# Per-trace unique edges (src,dst), parallel: traces/*.lst.lz4 -> uniqe/<name>.e
A=$1; D=/home/hyunjung/work/Winkernel_RL/runs/cov/inputs/${A}_s2; mkdir -p $D/uniqe
ls $D/traces/*.lst.lz4 | xargs -P 18 -I{} sh -c 'o='$D'/uniqe/$(basename {} .lst.lz4).e; if [ ! -s $o ]; then lz4cat {} | grep -v "^ffffffffffffffff" | sort -u > $o.tmp && mv $o.tmp $o; fi'
echo "UNIQE $A DONE $(ls $D/uniqe | wc -l)"
