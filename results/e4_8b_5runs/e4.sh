#!/bin/bash
# E4: the success test with 5 runs. 8B at the 50% limit, unmodified vs pager,
# 5 rounds in alternating order, on VCL-4. Same settings as E1 and the grid:
# limit 2525 MB = 179 MB non-weight + 2346 MB budget (50% of the 4692 MB file).
# Each run is copied to the repo as soon as it finishes.
# Uses sudo only to clear the page cache before each run.
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
M=~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
B=$HOME/llama.cpp/build/bin/llama-completion
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello"
S="systemd-run --user --wait --pipe --collect -q -p MemoryMax=2525M -p MemorySwapMax=0"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=2346"
REPO=/mnt/ncsudrive/v/vbhujle/OS_project
REF=$REPO/results/grid/8b/nolimit/normal_r1.out
D=~/e4_8b_5runs; OUT=$REPO/results/e4_8b_5runs; mkdir -p "$D" "$OUT"

test -s "$REF" || { echo "missing or empty $REF"; exit 1; }
cmp -s "$REPO/pager/llama-pager.h" src/llama-pager.h || { echo "src/llama-pager.h differs from the repo"; exit 1; }
hostname; uname -r; date

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
run() {  # system, round
  name=$1_r$2
  [ -f "$D/$name.done" ] && return 0
  case $1 in normal) envs="" ;; pager) envs=$P ;; esac
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  $S env $envs /usr/bin/time -v "$B" $BASE > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s "$D/$name.out" ] && cmp -s "$REF" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  echo "$(date +%T) $name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o peak_KB=$peak" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

for r in 1 2 3 4 5; do
  if [ $((r % 2)) -eq 1 ]; then run normal $r; run pager $r; else run pager $r; run normal $r; fi
done
grep -h "^\[pager\] budget" "$D/pager_r1.err"
cp src/llama-pager.h "$OUT/"
date
echo ALL DONE
