#!/bin/bash
# Runs E16, E17, E15, E18, E19 one after another on VCL-6 (started 2026-11-17).
# Shortest and most basic first; the long final grid last. Each experiment is
# resumable (finished runs are skipped), so rerunning this continues where it
# stopped. Stops if an experiment ends without "ALL DONE".
#   tmux new -d -s queue "bash ~/llama-uffd-pager/results/queue_e15_e19.sh > ~/queue.log 2>&1"
R=~/llama-uffd-pager/results
for e in e16_lower_bound/e16 e17_correctness/e17 e15_fault_wait/e15 e18_pin_place/e18 e19_final_grid/e19; do
  n=$(basename $e)
  echo "$(date '+%F %T') start $n"
  bash $R/$e.sh >> ~/$n.log 2>&1
  if ! tail -1 ~/$n.log | grep -q "ALL DONE"; then
    echo "$(date '+%F %T') $n stopped without ALL DONE; queue stopped"; tail -5 ~/$n.log; exit 1
  fi
  echo "$(date '+%F %T') done $n"
done
echo "$(date '+%F %T') QUEUE DONE"
