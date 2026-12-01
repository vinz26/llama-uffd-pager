#!/bin/bash
# E9: the headline at each system's best thread count, in one session.
# 8B at the 50% limit (budget 2346, limit 2525): unmodified -t 4 and -t 3,
# pager -t 4 and -t 3, 5 shuffled rounds. Then 3B at 50% (budget 962, limit
# 1128), same four settings, 3 rounds, if time allows (kill it if not).
# P6c found the pager faster with -t 3 and unmodified faster with -t 4, but on
# different days; this confirms "unmodified -t 4 vs pager -t 3" side by side.
# Each run is copied to the repo as soon as it finishes.
# Uses sudo only to clear the page cache before each run.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/thread_counts}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=$HOME/llama.cpp/build/bin/llama-completion
D=~/e9; OUT=$RESULTS_DIR/runs; mkdir -p "$D" "$OUT"

for m in 3b 8b; do test -s "$REPO/results/first_grid/$m/nolimit/normal_r1.out" || { echo "missing $m reference"; exit 1; }; done
cmp -s "$REPO/pager/llama-pager.h" src/llama-pager.h || { echo "src/llama-pager.h differs from the repo"; exit 1; }
[ "$B" -nt src/llama-pager.h ] || { echo "the build is older than llama-pager.h"; exit 1; }
hostname; uname -r; nproc; grep -m1 "model name" /proc/cpuinfo; free -m; date

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
run() {  # model, system, threads, round
  name=$1_$2_t$3_r$4
  [ -f "$D/$name.done" ] && return 0
  case $1 in
    3b) f=Llama-3.2-3B-Instruct-Q4_K_M.gguf;    budget=962;  mem=1128M ;;
    8b) f=Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf; budget=2346; mem=2525M ;;
  esac
  envs=""
  [ "$2" = pager ] && envs="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=$budget"
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  systemd-run --user --wait --pipe --collect -q -p MemoryMax=$mem -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env $envs /usr/bin/time -v "$B" -m ~/models/$f -no-cnv -c 512 -ngl 0 -t $3 --temp 0 --no-repack -n 64 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s "$D/$name.out" ] && cmp -s "$REPO/results/first_grid/$1/nolimit/normal_r1.out" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  echo "$(date +%T) $name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$ms\" output=$o peak_KB=$peak" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

rounds() {  # model, number of rounds
  for r in $(seq 1 $2); do
    for s in normal pager; do for t in 3 4; do echo "$s $t"; done; done | shuf | while read -r s t; do run "$1" "$s" "$t" "$r"; done
  done
}
rounds 8b 5
rounds 3b 3
cp src/llama-pager.h "$RESULTS_DIR/"
date
echo ALL DONE
