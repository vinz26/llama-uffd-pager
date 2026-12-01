#!/bin/bash
# A3: loading ahead off vs on (3 workers), and on with 1 / 2 / 4 workers, plus normal llama.cpp.
# 3 rounds, interleaved. All under the 1105 MB limit, page cache cleared before each run.
# Then a perf profile of loading ahead with 3 workers.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/worker_count}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -p Hello"
S="systemd-run --user --scope -q -p MemoryMax=1105M -p MemorySwapMax=0"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962"
D=~/a3; mkdir -p $D
rd() { awk "/^pgpgin /{print \$2}" /proc/vmstat; }
run() {  # name, reference output, then the command
  name=$1; ref=$2; shift 2
  sync; sudo sh -c "echo 3 > /proc/sys/vm/drop_caches"
  a=$(rd)
  "$@" > $D/out_$name.txt 2> $D/err_$name.txt
  ec=$?; b=$(rd)
  t=$(grep -oE "[0-9.]+ ms per token" $D/err_$name.txt | tail -1)
  cmp -s $ref $D/out_$name.txt && o=IDENTICAL || o=DIFFERENT
  echo "$name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o $(grep -oE "Maximum resident set size \(kbytes\): [0-9]+" $D/err_$name.txt) | $(grep -E "^\[pager\] faults" $D/err_$name.txt | cut -c9-)"
}
B="/usr/bin/time -v ./build/bin/llama-completion $BASE -n 64"
for r in 1 2 3; do
  run normal_r$r   ~/out_normal.txt $S $B
  run off_w3_r$r   ~/out_normal.txt $S env $P LLAMA_PAGER_AHEAD=0 LLAMA_PAGER_WORKERS=3 $B
  for w in 1 2 3 4; do
    run on_w${w}_r$r ~/out_normal.txt $S env $P LLAMA_PAGER_WORKERS=$w $B
  done
done
run perf_on_w3 ~/prof/out_perf_normal.txt perf record -F 999 -g -o $D/on_w3.data -- $S env $P ./build/bin/llama-completion $BASE -n 16
echo ALL DONE
