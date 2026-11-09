#!/bin/bash
# E11: E9's thread comparison at the other 8B limits, 25% and 75%, in one session.
# Settings as in the grid and E7: 8B 25% budget 1173, limit 1352; 8B 75% budget
# 3519, limit 3698. Systems: unmodified -t 4 (its best, confirmed in E9 on both
# models), pager -t 3 and pager -t 4. 5 shuffled rounds.
# Each run is copied to the repo as soon as it finishes.
# Uses sudo only to clear the page cache before each run.
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=$HOME/llama.cpp/build/bin/llama-completion
REPO=/mnt/ncsudrive/v/vbhujle/OS_project
D=~/e11; OUT=$REPO/results/e11_threads/runs; mkdir -p "$D" "$OUT"
F=Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
REF=$REPO/results/grid/8b/nolimit/normal_r1.out

test -s "$REF" || { echo "missing 8b reference"; exit 1; }
cmp -s "$REPO/pager/llama-pager.h" src/llama-pager.h || { echo "src/llama-pager.h differs from the repo"; exit 1; }
[ "$B" -nt src/llama-pager.h ] || { echo "the build is older than llama-pager.h"; exit 1; }
hostname; uname -r; nproc; grep -m1 "model name" /proc/cpuinfo; free -m; date

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
run() {  # limit pct, system, threads, round
  name=8b_$1_$2_t$3_r$4
  [ -f "$D/$name.done" ] && return 0
  case $1 in
    25) budget=1173; mem=1352M ;;
    75) budget=3519; mem=3698M ;;
  esac
  envs=""
  [ "$2" = pager ] && envs="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=$budget"
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  systemd-run --user --wait --pipe --collect -q -p MemoryMax=$mem -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env $envs /usr/bin/time -v "$B" -m ~/models/$F -no-cnv -c 512 -ngl 0 -t $3 --temp 0 --no-repack -n 64 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s "$D/$name.out" ] && cmp -s "$REF" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  echo "$(date +%T) $name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$ms\" output=$o peak_KB=$peak" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

for r in 1 2 3 4 5; do
  for x in "25 normal 4" "25 pager 3" "25 pager 4" "75 normal 4" "75 pager 3" "75 pager 4"; do echo "$x"; done | shuf |
    while read -r p s t; do run "$p" "$s" "$t" "$r"; done
done
cp src/llama-pager.h "$REPO/results/e11_threads/"
date
echo ALL DONE
