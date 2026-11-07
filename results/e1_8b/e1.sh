#!/bin/bash
# E1: first 8B result. Unmodified vs pager at the 50% limit, 3 alternating rounds.
# Limit 2525 MB = 179 MB non-weight (4632 MB peak - 4453 MB installed, no budget)
#               + 2346 MB budget (50% of the 4692 MB region).
# Needs ~/out8_normal.txt: unmodified output with no limit, same flags.
# Uses sudo only to clear the page cache before each run.
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
M=~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
REF=~/out8_normal.txt
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello"
B=$HOME/llama.cpp/build/bin/llama-completion
S="systemd-run --user --wait --pipe --collect -q -p MemoryMax=2525M -p MemorySwapMax=0"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=2346"
D=~/e1_8b; mkdir -p $D
REPO=/mnt/ncsudrive/v/vbhujle/OS_project

test -s $REF || { echo "missing or empty $REF"; exit 1; }
hostname; uname -r; date

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
run() {  # name, then the command
  name=$1; shift
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  "$@" > $D/out_$name.txt 2> $D/err_$name.txt < /dev/null
  ec=$?; b=$(rd)
  t=$(grep " eval time" $D/err_$name.txt | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s $D/out_$name.txt ] && cmp -s $REF $D/out_$name.txt; then o=IDENTICAL; else o=DIFFERENT; fi
  echo "$name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o peak_KB=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' $D/err_$name.txt | grep -oE '[0-9]+$') | $(grep -E '^\[pager\] faults' $D/err_$name.txt | cut -c9-)"
}

for r in 1 2 3; do
  run normal_r$r $S /usr/bin/time -v $B $BASE
  run pager_r$r  $S env $P /usr/bin/time -v $B $BASE
done
grep -h "^\[pager\] budget" $D/err_pager_r1.txt

cp $HOME/llama.cpp/src/llama-pager.h $D/
cp $D/* $REPO/results/e1_8b/ && echo "copied to $REPO/results/e1_8b"
date
echo ALL DONE
