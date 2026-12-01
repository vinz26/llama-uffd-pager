#!/bin/bash
# E15: how long llama.cpp's threads wait in page faults, measured the same way
# for every system (D-76). bpftrace times every call to the kernel's
# handle_mm_fault() made by the llama-completion process: a file-backed fault
# waits for the disk inside it, and a userfaultfd fault sleeps inside it
# (handle_userfault) until a pager worker installs the page.
# Printed at the end: total time and count, a histogram (microseconds), the
# total per thread, and the total per second of the run.
# Systems at the 50% limit, both models, "Hello", 64 tokens, 2 shuffled rounds:
#   normal t4 (unmodified), sequential t4 (best one-line hint), stream t3
#   (full hints baseline), pager t3 and pager t4.
# All runs start through sudo systemd-run --uid with LimitMEMLOCK=infinity.
# Logs stay in ~/e15 on the VM and are copied to the repo from the Mac.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/page_fault_wait}"   # where results are saved (reproduce.sh sets this)
set -u
export LC_ALL=C
B=~/llama.cpp/build/bin/llama-completion
D=~/e15; mkdir -p "$D"
for s in llama-pager.h llama-pager.cpp; do
  cmp -s $REPO/pager/$s ~/llama.cpp/src/$s || { echo "$s differs from the repo"; exit 1; }
done
hostname; uname -r; bpftrace --version; date

mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }

run() {  # model, system, threads, round
  m=$1; sys=$2; t=$3; r=$4; name=${m}_${sys}_t${t}_r$r
  [ -f "$D/$name.done" ] && return 0
  case $m in 3b) budget=962; mem=1128M ;; 8b) budget=2346; mem=2525M ;; esac
  case $sys in
    normal) envs=() ;;
    pager)  envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=$budget) ;;
    *)      envs=(LLAMA_HINTS=$sys LLAMA_PAGER_BUDGET_MB=$budget) ;;
  esac
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  sudo -n bpftrace -q -e '
    BEGIN { @t0 = nsecs; printf("TRACING\n"); }
    kprobe:handle_mm_fault /comm == "llama-completio"/ { @s[tid] = nsecs; }
    kretprobe:handle_mm_fault /@s[tid]/ {
      $d = nsecs - @s[tid]; delete(@s[tid]);
      @total_ns = sum($d); @faults = count(); @us = hist($d / 1000);
      @per_tid_ns[tid] = sum($d);
      @per_sec_ns[(nsecs - @t0) / 1000000000] = sum($d);
    }
    END { clear(@s); delete(@t0); }' > "$D/$name.bt" 2> "$D/$name.bt.err" &
  bt=$!
  for i in $(seq 60); do grep -q TRACING "$D/$name.bt" 2>/dev/null && break; sleep 1; done
  grep -q TRACING "$D/$name.bt" || { echo "bpftrace did not start"; cat "$D/$name.bt.err"; exit 1; }
  t0=$(date +%s.%N)
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" \
    -p MemoryMax=$mem -p MemorySwapMax=0 -p LimitMEMLOCK=infinity -p RuntimeMaxSec=1800 \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$(mf $m)" -no-cnv -c 512 -ngl 0 -t $t --temp 0 --no-repack -n 64 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; t1=$(date +%s.%N)
  sudo -n pkill -INT -x bpftrace; wait $bt 2>/dev/null
  for i in $(seq 120); do pgrep -x bpftrace > /dev/null || break; sleep 1; done
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  ref=$REPO/results/first_grid/$m/nolimit/normal_r1.out
  if [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  wait_s=$(awk '/^@total_ns:/ {printf "%.1f", $2 / 1e9}' "$D/$name.bt")
  nf=$(awk '/^@faults:/ {print $2}' "$D/$name.bt")
  wall=$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.1f", b - a }')
  echo "$(date +%T) $name exit=$ec wall_s=$wall eval=\"$ms\" output=$o fault_wait_s=$wait_s faults=$nf" | tee "$D/$name.done"
}

SETTINGS="normal:4 sequential:4 stream:3 pager:3 pager:4"
for r in 1 2; do
  for m in 8b 3b; do
    for s in $(printf '%s\n' $SETTINGS | shuf); do run $m "${s%%:*}" "${s##*:}" $r; done
  done
done
date
echo ALL DONE
