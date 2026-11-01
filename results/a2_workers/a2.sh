#!/bin/bash
# A2: worker threads 1 / 2 / 3 / 4 with 8 MB O_DIRECT reads, plus normal llama.cpp. 3 rounds, interleaved.
# All under the 1105 MB limit, page cache cleared before each run. Then perf profiles of 1 and 4 workers.
cd ~/llama.cpp
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -p Hello"
S="systemd-run --user --scope -q -p MemoryMax=1105M -p MemorySwapMax=0"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 LLAMA_PAGER_CHUNK_KB=8192"
D=~/a2; mkdir -p $D
rd() { awk "/^pgpgin /{print \$2}" /proc/vmstat; }
run() {  # name, reference output, then the command
  name=$1; ref=$2; shift 2
  sync; sudo sh -c "echo 3 > /proc/sys/vm/drop_caches"
  a=$(rd)
  "$@" > $D/out_$name.txt 2> $D/err_$name.txt
  ec=$?; b=$(rd)
  t=$(grep -oE "[0-9.]+ ms per token" $D/err_$name.txt | tail -1)
  cmp -s $ref $D/out_$name.txt && o=IDENTICAL || o=DIFFERENT
  echo "$name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o $(grep -oE "Maximum resident set size \(kbytes\): [0-9]+" $D/err_$name.txt) $(grep -oE "joined a load in progress: [0-9]+" $D/err_$name.txt)"
}
for r in 1 2 3; do
  run normal_r$r ~/out_normal.txt $S /usr/bin/time -v ./build/bin/llama-completion $BASE -n 64
  for w in 1 2 3 4; do
    run w${w}_r$r ~/out_normal.txt $S env $P LLAMA_PAGER_WORKERS=$w /usr/bin/time -v ./build/bin/llama-completion $BASE -n 64
  done
done
for w in 1 4; do
  run perf_w$w ~/prof/out_perf_normal.txt perf record -F 999 -g -o $D/w$w.data -- $S env $P LLAMA_PAGER_WORKERS=$w ./build/bin/llama-completion $BASE -n 16
done
echo ALL DONE
