#!/bin/bash
# O_DIRECT comparison. All under the same 1105 MB limit, page cache cleared first.
cd ~/llama.cpp
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -p Hello"
LIM="-p MemoryMax=1105M -p MemorySwapMax=0"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962"
D=~/direct; mkdir -p $D
rd() { awk "/^pgpgin /{print \$2}" /proc/vmstat; }
run() {  # name, env settings ("-" for none), then the rest of the command
  name=$1; envs=$2; shift 2
  sync; sudo sh -c "echo 3 > /proc/sys/vm/drop_caches"
  a=$(rd)
  [ "$envs" = - ] && envs=""
  "$@" > $D/out_$name.txt 2> $D/err_$name.txt
  ec=$?; b=$(rd)
  echo "== $name exit=$ec read_MB=$(( (b - a) / 1024 ))"
  cmp -s ~/out_normal.txt $D/out_$name.txt && echo "OUTPUT: IDENTICAL" || echo "OUTPUT: DIFFERENT"
  grep -E "^\[pager\] (on|faults|O_DIRECT)| eval time|Maximum resident" $D/err_$name.txt
}
S="systemd-run --user --scope -q $LIM"
B="/usr/bin/time -v ./build/bin/llama-completion $BASE -n 64"
run normal     - $S $B
run buf256     - $S env $P LLAMA_PAGER_DIRECT=0 $B
run dio256     - $S env $P $B
run dio1024    - $S env $P LLAMA_PAGER_CHUNK_KB=1024 $B
run dio4096    - $S env $P LLAMA_PAGER_CHUNK_KB=4096 $B
run perf_dio256 - perf record -F 999 -g -o $D/dio256.data -- $S env $P ./build/bin/llama-completion $BASE -n 16
echo ALL DONE
