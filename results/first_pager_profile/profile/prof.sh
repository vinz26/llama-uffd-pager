#!/bin/bash
# Profiling runs for O-10. All under the same 1105 MB limit, page cache cleared first.
cd ~/llama.cpp
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
BASE="-m $M -no-cnv -c 512 -ngl 0 --temp 0 --no-repack -p Hello"
LIM="-p MemoryMax=1105M -p MemorySwapMax=0"
PAGER="env LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962"
drop() { sync; sudo sh -c "echo 3 > /proc/sys/vm/drop_caches"; }
run() {  # name, then the command
  name=$1; shift
  drop
  "$@" > ~/prof/out_$name.txt 2> ~/prof/err_$name.txt
  echo "== $name exit=$?"
  grep -E " eval time" ~/prof/err_$name.txt
}
mkdir -p ~/prof
# 1-2: perf profiles, 16 tokens, 4 threads
run perf_pager  perf record -F 999 -g -o ~/prof/pager.data  -- systemd-run --user --scope -q $LIM $PAGER ./build/bin/llama-completion $BASE -t 4 -n 16
run perf_normal perf record -F 999 -g -o ~/prof/normal.data -- systemd-run --user --scope -q $LIM ./build/bin/llama-completion $BASE -t 4 -n 16
# 3-4: timing with 3 compute threads, 64 tokens (compare with the -t 4 runs in results/first_pager_profile)
run t3_pager  systemd-run --user --scope -q $LIM $PAGER ./build/bin/llama-completion $BASE -t 3 -n 64
run t3_normal systemd-run --user --scope -q $LIM ./build/bin/llama-completion $BASE -t 3 -n 64
echo ALL DONE
