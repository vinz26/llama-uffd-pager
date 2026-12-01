#!/bin/bash
# E5: does the pager gain more on a slower disk? The VCL disk is far faster than
# an SSD, so cap disk reads with the cgroup io controller (IOReadBandwidthMax) at
# 2000 MB/s (NVMe-like) and 500 MB/s (SATA-SSD-like), and also run with no cap.
# 3B at the 50% limit (budget 962 MB, limit 1128 MB), unmodified vs pager,
# 3 shuffled rounds, on VCL-4.
#
# Runs as a system unit with --uid (so still as this user): the io controller
# isn't delegated to the user's systemd. Checked before: a 1 GB read under a
# 200 MB/s cap took 5.4 s (direct, buffered and plain reads alike), 0.3 s without.
# Each run is copied to the repo as soon as it finishes.
# Uses sudo for systemd-run and to clear the page cache.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/slow_disk_3b}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp || exit 1
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
B=$HOME/llama.cpp/build/bin/llama-completion
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962"
DEV=$(findmnt -no SOURCE --target "$M")
REF=$REPO/results/first_grid/3b/nolimit/normal_r1.out
D=~/e5_slow_disk; OUT=$RESULTS_DIR; mkdir -p "$D" "$OUT"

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
    -p MemoryMax=1128M -p MemorySwapMax=0 -p RuntimeMaxSec=1800 "${cap[@]}" \
    env $envs /usr/bin/time -v "$B" $BASE > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s "$D/$name.out" ] && cmp -s "$REF" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  echo "$(date +%T) $name exit=$ec seconds=$(( $(date +%s) - t0 )) read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

for r in 1 2 3; do
  for s in $(printf '%s\n' normal:none pager:none normal:2000 pager:2000 normal:500 pager:500 | shuf); do
    run "${s%%:*}" "${s##*:}" "$r"
  done
done
cp src/llama-pager.h "$OUT/"
date
echo ALL DONE
