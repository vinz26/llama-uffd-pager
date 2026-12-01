#!/bin/bash
# A1: read size 4 / 8 / 16 MB with O_DIRECT, plus normal llama.cpp. 3 rounds, interleaved.
# All under the 1105 MB limit, page cache cleared before each run.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/read_size}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -p Hello -n 64"
S="systemd-run --user --scope -q -p MemoryMax=1105M -p MemorySwapMax=0"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962"
D=~/a1; mkdir -p $D
rd() { awk "/^pgpgin /{print \$2}" /proc/vmstat; }
run() {  # name, then the command
  name=$1; shift
  sync; sudo sh -c "echo 3 > /proc/sys/vm/drop_caches"
  a=$(rd)
  "$@" > $D/out_$name.txt 2> $D/err_$name.txt
  ec=$?; b=$(rd)
  t=$(grep -oE "[0-9.]+ ms per token" $D/err_$name.txt | tail -1)
  cmp -s ~/out_normal.txt $D/out_$name.txt && o=IDENTICAL || o=DIFFERENT
  echo "$name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o $(grep -oE "Maximum resident set size \(kbytes\): [0-9]+" $D/err_$name.txt)"
}
for r in 1 2 3; do
  run normal_r$r $S /usr/bin/time -v ./build/bin/llama-completion $BASE
  for kb in 4096 8192 16384; do
    run dio${kb}_r$r $S env $P LLAMA_PAGER_CHUNK_KB=$kb /usr/bin/time -v ./build/bin/llama-completion $BASE
  done
done
echo ALL DONE
