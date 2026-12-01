#!/bin/bash
# E6: E5 on the 8B model. 8B at the 50% limit (budget 2346 MB, limit 2525 MB),
# unmodified vs pager, disk reads capped at 1000 and 500 MB/s, and no cap,
# 3 shuffled rounds, on VCL-4.
#
# Like E5, runs as a system unit with --uid (so still as this user), because the
# io controller isn't delegated to the user's systemd.
# Each run is copied to the repo as soon as it finishes.
# Uses sudo for systemd-run and to clear the page cache.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/slow_disk_8b}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp || exit 1
M=~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
B=$HOME/llama.cpp/build/bin/llama-completion
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=2346"
DEV=$(findmnt -no SOURCE --target "$M")
REF=$REPO/results/first_grid/8b/nolimit/normal_r1.out
D=~/e6_8b_slow_disk; OUT=$RESULTS_DIR; mkdir -p "$D" "$OUT"

test -s "$REF" || { echo "missing or empty $REF"; exit 1; }
cmp -s "$REPO/pager/llama-pager.h" src/llama-pager.h || { echo "src/llama-pager.h differs from the repo"; exit 1; }
hostname; uname -r; date; echo "device: $DEV"

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
run() {  # system, cap (none or MB/s), round
  name=$1_$2_r$3
  [ -f "$D/$name.done" ] && return 0
  case $1 in normal) envs="" ;; pager) envs=$P ;; esac
  cap=(); [ "$2" != none ] && cap=(-p "IOReadBandwidthMax=$DEV ${2}M")
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd); t0=$(date +%s)
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" \
    -p MemoryMax=2525M -p MemorySwapMax=0 -p RuntimeMaxSec=1800 "${cap[@]}" \
    env $envs /usr/bin/time -v "$B" $BASE > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s "$D/$name.out" ] && cmp -s "$REF" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  echo "$(date +%T) $name exit=$ec seconds=$(( $(date +%s) - t0 )) read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

for r in 1 2 3; do
  for s in $(printf '%s\n' normal:none pager:none normal:1000 pager:1000 normal:500 pager:500 | shuf); do
    run "${s%%:*}" "${s##*:}" "$r"
  done
done
cp src/llama-pager.h "$OUT/"
date
echo ALL DONE
