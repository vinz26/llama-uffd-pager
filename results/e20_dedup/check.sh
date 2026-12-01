#!/bin/bash
# Quick check of D-78 and D-79 before E20, on the new machine (VCL-7).
# 1. No limit: unmodified and pager, both models, against the grid's reference output.
# 2. 3B at 50% (budget 962, limit 1128M), pager -t 3 with 1 worker, dedup on and off:
#    output, disk reads against MB installed, and the two new counters.
# One run each; this checks that it works, not how fast it is.
set -u
export LC_ALL=C
REPO=~/llama-uffd-pager
B=~/llama.cpp/build/bin/llama-completion
D=~/e20_check; mkdir -p "$D"
cp ~/llama.cpp/src/llama-pager.h ~/llama.cpp/src/llama-pager.cpp "$D/"
mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }
vm() { awk -v k="$1" '$1 == k { print $2 }' /proc/vmstat; }
hostname; uname -r; date

run() {  # name, model, threads, memory limit, env...
  name=$1 m=$2 t=$3 mem=$4; shift 4
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'
  rd0=$(vm pgpgin)
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" \
    -p MemoryMax=$mem -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env "$@" /usr/bin/time -v "$B" -m "$(mf $m)" -no-cnv -c 512 -ngl 0 -t $t --temp 0 --no-repack \
    -n 64 -p Hello > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if cmp -s "$REPO/results/grid/$m/nolimit/normal_r1.out" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  echo "$name exit=$ec read_MB=$(( ($(vm pgpgin) - rd0) / 1024 )) eval=\"$ms\" output=$o"
  grep "^\[pager\] \(faults\|queued\|LLAMA_PAGER_DEDUP\)" "$D/$name.err" | sed 's/^/    /'
}

run 3b_nolimit_normal 3b 4 infinity LC_ALL=C
run 3b_nolimit_pager  3b 3 infinity LLAMA_PAGER=1
run 8b_nolimit_normal 8b 4 infinity LC_ALL=C
run 8b_nolimit_pager  8b 3 infinity LLAMA_PAGER=1
run 3b_50_pager_w1_d1 3b 3 1128M LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 LLAMA_PAGER_WORKERS=1 LLAMA_PAGER_DEDUP=1
run 3b_50_pager_w1_d0 3b 3 1128M LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 LLAMA_PAGER_WORKERS=1 LLAMA_PAGER_DEDUP=0
run 3b_50_pager_w3_d1 3b 3 1128M LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962 LLAMA_PAGER_WORKERS=3 LLAMA_PAGER_DEDUP=1
date
echo ALL DONE
