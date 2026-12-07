#!/bin/bash
# Defragment host memory before starting VMs (Nyx KVM ToPA needs high-order pages).
sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null; echo 1 | sudo tee /proc/sys/vm/compact_memory >/dev/null
echo "order>=10 free blocks: $(awk '/Normal/{print $NF}' /proc/buddyinfo)"
