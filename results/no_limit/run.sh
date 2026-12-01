#!/bin/bash
# E8: why is the pager slower when memory isn't tight (0.84x with no limit in the grid)?
# Part 1: both models, no limit, 3 systems, 5 shuffled rounds:
#   normal = unmodified llama.cpp (weights are file pages from mmap)
#   anon   = unmodified with --load-mode none (weights copied into ordinary anonymous memory)
#   pager  = LLAMA_PAGER=1, no budget (weights are anonymous pages filled by UFFDIO_COPY)
# If anon is as slow as the pager, the cost comes from anonymous memory, not the pager.
# Part 2: 3B, -n 64, each system once under perf record and once under perf stat.
# perf needs kernel.perf_event_paranoid=-1 and kernel.kptr_restrict=0 (as in D-51);
# the old values are put back at the end.
# Each run is copied to the repo as soon as it finishes.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/no_limit}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=$HOME/llama.cpp/build/bin/llama-completion
D=~/e8_overhead; OUT=$RESULTS_DIR; mkdir -p "$D" "$OUT"

for m in 3b 8b; do test -s "$REPO/results/first_grid/$m/nolimit/normal_r1.out" || { echo "missing $m reference"; exit 1; }; done
cmp -s "$REPO/pager/llama-pager.h" src/llama-pager.h || { echo "src/llama-pager.h differs from the repo"; exit 1; }
hostname; uname -r; date; cat /sys/kernel/mm/transparent_hugepage/enabled

mfile() { case $1 in 3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;; 8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;; esac; }
setup() {  # system -> envs and extra flags
  envs=""; extra=""
  case $1 in anon) extra="--load-mode none" ;; pager) envs="LLAMA_PAGER=1" ;; esac
}
rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
check() {  # model, name
  if [ -s "$D/$2.out" ] && cmp -s "$REPO/results/first_grid/$1/nolimit/normal_r1.out" "$D/$2.out"; then echo IDENTICAL; else echo DIFFERENT; fi
}
run() {  # model, system, round
  name=$1_$2_r$3
  [ -f "$D/$name.done" ] && return 0
  setup "$2"
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  systemd-run --user --wait --pipe --collect -q -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env $envs /usr/bin/time -v "$B" -m "$(mfile "$1")" -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello $extra \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  echo "$(date +%T) $name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$(check "$1" "$name") peak_KB=$peak" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

for r in 1 2 3 4 5; do
  for s in $(printf '%s\n' 3b:normal 3b:anon 3b:pager 8b:normal 8b:anon 8b:pager | shuf); do
    run "${s%%:*}" "${s##*:}" "$r"
  done
done

# Part 2: profiles, 3B, no cgroup needed with no limit.
old_p=$(cat /proc/sys/kernel/perf_event_paranoid); old_k=$(cat /proc/sys/kernel/kptr_restrict)
sudo -n sysctl -q -w kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0
for s in normal anon pager; do
  setup $s
  name=perf_3b_$s
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'
  env $envs perf record -F 999 -g -o "$D/$name.data" -- "$B" -m "$(mfile 3b)" -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello $extra \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  perf report -i "$D/$name.data" --no-children --sort dso,sym --stdio 2>/dev/null | grep -v '^$' | head -60 > "$D/$name.top.txt"
  perf report -i "$D/$name.data" --no-children --sort comm,dso --stdio 2>/dev/null | grep -v '^$' | head -40 > "$D/$name.threads.txt"
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'
  env $envs perf stat -e task-clock,page-faults,dTLB-load-misses,dTLB-loads,iTLB-load-misses,cache-misses -o "$D/stat_3b_$s.txt" -- \
    "$B" -m "$(mfile 3b)" -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello $extra \
    > "$D/stat_3b_$s.out" 2> "$D/stat_3b_$s.err" < /dev/null
  t1=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  t2=$(grep " eval time" "$D/stat_3b_$s.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  echo "$(date +%T) $name eval=\"$t1\" output=$(check 3b $name) | stat eval=\"$t2\" output=$(check 3b stat_3b_$s)"
  cp "$D/$name".{out,err,top.txt,threads.txt} "$D/stat_3b_$s".* "$OUT/"
done
sudo -n sysctl -q -w kernel.perf_event_paranoid=$old_p kernel.kptr_restrict=$old_k
cp src/llama-pager.h "$OUT/"
date
echo ALL DONE
