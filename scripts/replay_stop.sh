#!/bin/bash
# Stop the replay batch cleanly (batch -> decoders -> kafl cov -> VMs) and clear half-written decode markers.
for p in $(pgrep -f "scripts/replay_batch.sh"); do kill $p; done
for p in $(pgrep -f "scripts/replay_decode.sh"); do kill $p; done
for p in $(pgrep -f "xargs -r -P"); do kill $p; done
sleep 1
for p in $(pgrep -x ptdump_static); do kill $p; done
for p in $(pgrep -f "bin/kafl cov"); do kill $p; done
sleep 4
for p in $(pgrep -f "qemu-system-x86_64"); do kill $p; done
sleep 2
rm -f /home/hyunjung/work/Winkernel_RL/runs/cov/b/*/input/traces/*.fail /home/hyunjung/work/Winkernel_RL/runs/cov/b/*/input/traces/*.tmp \
      /home/hyunjung/work/Winkernel_RL/runs/cov/b/*/input/decode_fail.txt
rm -rf /home/hyunjung/work/Winkernel_RL/runs/cov/b/*/input/dec_tmp
echo "left: $(pgrep -f 'replay_batch|replay_decode|bin/kafl cov|qemu-system|ptdump_static' | wc -l)"
