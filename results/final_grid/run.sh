#!/bin/bash
# E19: the final grid (D-77), on one machine with the final code.
# Models: 3B, 8B. Limits: 25/50/75/100% of the file + non-weight memory (as the
# grid, D-67), and no limit. Systems, each at its best thread count from E9/E14:
#   normal:4      unmodified llama.cpp
#   swap:4        --load-mode none (weights in anonymous memory), swap allowed
#   sequential:4  LLAMA_HINTS=sequential (the best one-line hint, E14)
#   stream:3      LLAMA_HINTS=stream (the proposal's full hints baseline, D-73)
#   pager:3       the pager at its best thread count
#   pager:4       the pager at the old grid's thread count
# Not run: swap and stream with no limit (nothing to swap; stream needs a budget).
# 5 rounds; swap only in rounds 1-3 (it is by far the slowest, and its place is
# settled). Each round runs every remaining setting once, in shuffled order.
# All runs start through sudo systemd-run --uid with LimitMEMLOCK=infinity.
# Logs stay in ~/e19 on the VM and are copied to the repo from the Mac.
# First run on VCL-6 (2026-11-17) was left incomplete and erased; rerun on VCL-7
# with the final code, including D-78 and D-79 (D-81). Needs about 3.7 GB of free
# swap for 8B at 25% (queue_e20_e19.sh adds a 4 GB swap file first).
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/final_grid}"   # where results are saved (reproduce.sh sets this)
set -u
export LC_ALL=C
B=~/llama.cpp/build/bin/llama-completion
D=~/e19; mkdir -p "$D"
for s in llama-pager.h llama-pager.cpp; do
  cmp -s $REPO/pager/$s ~/llama.cpp/src/$s || { echo "$s differs from the repo"; exit 1; }
  [ $B -nt ~/llama.cpp/src/$s ] || { echo "the build is older than $s"; exit 1; }
done
cp ~/llama.cpp/src/llama-pager.h ~/llama.cpp/src/llama-pager.cpp "$D/"   # the exact code this ran with
hostname; uname -r; swapon --show; date

mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }
region_mb()    { case $1 in 3b) echo 1925 ;; 8b) echo 4692 ;; esac; }
nonweight_mb() { case $1 in 3b) echo 166  ;; 8b) echo 179  ;; esac; }
vm() { awk -v k="$1" '$1 == k { print $2 }' /proc/vmstat; }

run() {  # model, limit (25|50|75|100|nolimit), system, threads, round
  m=$1; lim=$2; sys=$3; t=$4; r=$5; name=${m}_${lim}_${sys}_t${t}_r$r
  [ -f "$D/$name.done" ] && return 0
  region=$(region_mb $m); mem=infinity; budget=""
  if [ $lim != nolimit ]; then
    budget=$(( region * lim / 100 )); mem=$(( budget + $(nonweight_mb $m) ))M
  fi
  swapmax=0; flags=(); envs=()
  case $sys in
    normal) ;;
    swap)   flags=(--load-mode none); swapmax=infinity
            free=$(( $(awk '/^SwapFree:/ {print $2}' /proc/meminfo) / 1024 ))
            if [ "$free" -lt $(( region - budget + 200 )) ]; then
              echo "$(date +%T) SKIP $name: needs $(( region - budget + 200 )) MB of free swap, have $free"; return 0
            fi ;;
    pager)  envs=(LLAMA_PAGER=1); [ -n "$budget" ] && envs+=(LLAMA_PAGER_BUDGET_MB=$budget) ;;
    sequential) envs=(LLAMA_HINTS=sequential) ;;
    stream) envs=(LLAMA_HINTS=stream LLAMA_PAGER_BUDGET_MB=$budget) ;;
  esac
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  rd0=$(vm pgpgin); si0=$(vm pswpin); so0=$(vm pswpout); t0=$(date +%s)
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" \
    -p MemoryMax=$mem -p MemorySwapMax=$swapmax -p LimitMEMLOCK=infinity -p RuntimeMaxSec=3600 \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$(mf $m)" -no-cnv -c 512 -ngl 0 -t $t --temp 0 --no-repack \
    -n 64 -p Hello "${flags[@]}" > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  ref=$REPO/results/first_grid/$m/nolimit/normal_r1.out
  if [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  echo "$(date +%T) $name exit=$ec seconds=$(( $(date +%s) - t0 )) read_MB=$(( ($(vm pgpgin) - rd0) / 1024 ))" \
       "swapin=$(( $(vm pswpin) - si0 )) swapout=$(( $(vm pswpout) - so0 )) eval=\"$ms\" output=$o peak_KB=$peak" \
       "memory_limit=$mem budget_mb=${budget}" | tee "$D/$name.done"
}

for r in 1 2 3 4 5; do
  {
    for m in 3b 8b; do
      for lim in 25 50 75 100 nolimit; do
        for s in normal:4 swap:4 sequential:4 stream:3 pager:3 pager:4; do
          sys=${s%%:*}
          [ $lim = nolimit ] && { [ $sys = swap ] || [ $sys = stream ]; } && continue
          [ $sys = swap ] && [ $r -gt 3 ] && continue
          echo "$m $lim $sys ${s##*:}"
        done
      done
    done
  } | shuf | while read -r m lim sys t; do run $m $lim $sys $t $r; done
done
date
echo ALL DONE
