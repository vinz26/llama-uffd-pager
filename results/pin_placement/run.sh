#!/bin/bash
# E18: does spreading the pinned layers evenly (D-02) beat bunching them? (D-74)
# The pager, -t 3, with LLAMA_PAGER_PIN=spread (default), front (the first P
# layers) or back (the last P layers); same budget, so about the same number of
# pinned layers and the same bytes read. Both models at the 50% and 75% limits
# (at 25% the budget pins 0 or 1 layer, so placement can't matter).
# 5 shuffled rounds, "Hello", 64 tokens.
# All runs start through sudo systemd-run --uid, like E14 to E17.
# Logs stay in ~/e18 on the VM and are copied to the repo from the Mac.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/pin_placement}"   # where results are saved (reproduce.sh sets this)
set -u
export LC_ALL=C
B=~/llama.cpp/build/bin/llama-completion
D=~/e18; mkdir -p "$D"
for s in llama-pager.h llama-pager.cpp; do
  cmp -s $REPO/pager/$s ~/llama.cpp/src/$s || { echo "$s differs from the repo"; exit 1; }
done
hostname; uname -r; date

mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }
rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }

run() {  # model, limit, placement, round
  m=$1; lim=$2; place=$3; r=$4; name=${m}_l${lim}_${place}_r$r
  [ -f "$D/$name.done" ] && return 0
  case $m/$lim in
    3b/50) budget=962;  mem=1128M ;;
    3b/75) budget=1443; mem=1609M ;;
    8b/50) budget=2346; mem=2525M ;;
    8b/75) budget=3519; mem=3698M ;;
  esac
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" \
    -p MemoryMax=$mem -p MemorySwapMax=0 -p LimitMEMLOCK=infinity -p RuntimeMaxSec=1800 \
    env LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=$budget LLAMA_PAGER_PIN=$place \
    /usr/bin/time -v "$B" -m "$(mf $m)" -no-cnv -c 512 -ngl 0 -t 3 --temp 0 --no-repack -n 64 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  ref=$REPO/results/first_grid/$m/nolimit/normal_r1.out
  if [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  plan=$(grep -oE "pinned [0-9]+ of [0-9]+ layers \([0-9.]+ MB\):[0-9 ]*" "$D/$name.err" | head -1)
  echo "$(date +%T) $name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$ms\" output=$o plan=\"$plan\"" | tee "$D/$name.done"
}

for r in 1 2 3 4 5; do
  for ml in "8b 50" "8b 75" "3b 50" "3b 75"; do
    set -- $ml
    for p in $(printf '%s\n' spread front back | shuf); do run $1 $2 $p $r; done
  done
done
date
echo ALL DONE
