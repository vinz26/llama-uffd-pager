#!/bin/bash
# Runs E19 (the final grid, D-81) on VCL-7 once E20 has finished, so the two
# never run at the same time (started 2026-12-01).
#   tmux new -d -s queue "bash ~/llama-uffd-pager/results/queue_e20_e19.sh > ~/queue.log 2>&1"
# 1. waits until ~/e20.log ends with ALL DONE (E20 runs in its own tmux session)
# 2. adds a 4 GB swap file next to the 2 GB swap partition, as on VCL-6, so the
#    swap baseline can run 8B at 25% and 50% (only swap runs may swap; every
#    other run has MemorySwapMax=0)
# 3. runs E19; it is resumable, so rerunning this script continues where it stopped
set -u
R=~/llama-uffd-pager/results
echo "$(date '+%F %T') waiting for E20"
until tail -1 ~/e20.log 2>/dev/null | grep -q "ALL DONE"; do sleep 60; done
echo "$(date '+%F %T') E20 done"
if ! swapon --show=NAME --noheadings | grep -qx /swapfile; then
  sudo -n fallocate -l 4G /swapfile && sudo -n chmod 600 /swapfile && sudo -n mkswap /swapfile > /dev/null \
    && sudo -n swapon --priority -3 /swapfile || { echo "could not add the swap file"; exit 1; }
fi
swapon --show
echo "$(date '+%F %T') start e19"
bash $R/e19_final_grid/e19.sh >> ~/e19.log 2>&1
if tail -1 ~/e19.log | grep -q "ALL DONE"; then
  echo "$(date '+%F %T') QUEUE DONE"
else
  echo "$(date '+%F %T') e19 stopped without ALL DONE"; tail -5 ~/e19.log; exit 1
fi
