#!/bin/bash
# P6 microbenchmark: tests/page_layout_bench.c, 2048 MB, 10 repeats per pass,
# each mode in its own process, 5 shuffled rounds, on VCL-4.
B=~/plb/page_layout_bench
hostname; uname -r; date; cat /sys/kernel/mm/transparent_hugepage/enabled
for r in 1 2 3 4 5; do
  for m in $(printf '%s\n' 4k_seq 4k_scatter 2m_thp uffd uffd_coll | shuf); do
    echo "== round $r $m"; MODE=$m $B 2048 10 | tail -n +2
  done
done
date; echo ALL DONE
