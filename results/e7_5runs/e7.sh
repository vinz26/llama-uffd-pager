#!/bin/bash
# E7: 5 runs at the other limits: 8B at 25% and 75%, and 3B at 50%, unmodified vs
# pager, 5 rounds in alternating order, on VCL-4. Same settings as the grid:
# budget = X% of the whole file, limit = budget + non-weight memory.
#   8B 25%: budget 1173, limit 1352.  8B 75%: budget 3519, limit 3698.
#   3B 50%: budget 962,  limit 1128.
# Each run is copied to the repo as soon as it finishes.
# Uses sudo only to clear the page cache before each run.
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=$HOME/llama.cpp/build/bin/llama-completion
REPO=/mnt/ncsudrive/v/vbhujle/OS_project
D=~/e7_5runs; OUT=$REPO/results/e7_5runs; mkdir -p "$D" "$OUT"

for m in 3b 8b; do test -s "$REPO/results/grid/$m/nolimit/normal_r1.out" || { echo "missing $m reference"; exit 1; }; done
cmp -s "$REPO/pager/llama-pager.h" src/llama-pager.h || { echo "src/llama-pager.h differs from the repo"; exit 1; }
hostname; uname -r; date

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
run() {  # setting (model_pct), system, round
  set_=$1 name=$1_$2_r$3
  [ -f "$D/$name.done" ] && return 0
  case $set_ in
    8b_25) m=8b; f=Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf; budget=1173; limit=1352 ;;
    8b_75) m=8b; f=Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf; budget=3519; limit=3698 ;;
    3b_50) m=3b; f=Llama-3.2-3B-Instruct-Q4_K_M.gguf;      budget=962;  limit=1128 ;;
  esac
  envs=""; [ "$2" = pager ] && envs="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=$budget"
  ref=$REPO/results/grid/$m/nolimit/normal_r1.out
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd); t0=$(date +%s)
  systemd-run --user --wait --pipe --collect -q -p MemoryMax=${limit}M -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env $envs /usr/bin/time -v "$B" -m ~/models/$f -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  echo "$(date +%T) $name exit=$ec seconds=$(( $(date +%s) - t0 )) read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o peak_KB=$peak" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

for r in 1 2 3 4 5; do
  for s in 8b_25 8b_75 3b_50; do
    if [ $((r % 2)) -eq 1 ]; then run $s normal $r; run $s pager $r; else run $s pager $r; run $s normal $r; fi
  done
done
cp src/llama-pager.h "$OUT/"
date
echo ALL DONE
