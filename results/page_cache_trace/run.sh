#!/bin/bash
# E13: watch what Linux reads into and evicts from the page cache while
# unmodified llama.cpp runs under a memory limit (D-72). Tests the claim
# behind the whole project: that Linux evicts the layer needed next.
# Two kernel tracepoints, filtered to the model file's inode:
#   filemap:mm_filemap_add_to_page_cache       (a page of the file is read in)
#   filemap:mm_filemap_delete_from_page_cache  (a page of the file is evicted)
# bpftrace counts pages per (50 ms, 2 MiB of file) bucket in the kernel and
# prints the counts when the run ends; plot_e13.py maps file offsets to layers.
# Runs: unmodified, -t 4, "Hello", 16 tokens (18 passes over the weights):
#   3B at 50% and 75%, 8B at 50%; and with the hints baseline's whole-mapping
#   hints (D-73), which the E14 smoke test found change the reads a lot:
#   LLAMA_HINTS=sequential (3B and 8B at 50%) and random (3B at 50%).
#   Each run also repeats once without tracing, to measure the tracing overhead.
# Logs stay in ~/e13 on the VM and are copied to the repo from the Mac.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/page_cache_trace}"   # where results are saved (reproduce.sh sets this)
set -u
export LC_ALL=C
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=~/llama.cpp/build/bin/llama-completion
D=~/e13; mkdir -p "$D"
hostname; uname -r; bpftrace --version; date
cat /sys/kernel/mm/lru_gen/enabled

mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }

run() {  # model, limit (50|75), hint (none|sequential|random), traced (yes|no)
  m=$1; lim=$2; hint=$3; tr=$4; name=${m}_l${lim}_${hint}_$([ $tr = yes ] && echo trace || echo plain)
  envs=(); [ $hint != none ] && envs=(LLAMA_HINTS=$hint)
  [ -f "$D/$name.done" ] && return 0
  case $m/$lim in
    3b/50) mem=1128M ;;
    3b/75) mem=1609M ;;
    8b/50) mem=2525M ;;
  esac
  f=$(mf $m); ino=$(stat -c %i "$f")
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  if [ $tr = yes ]; then
    # 50 ms x 2 MiB buckets; @a = pages added, @d = pages evicted. A folio of
    # order k is 2^k pages.
    sudo -n env BPFTRACE_MAX_MAP_KEYS=2000000 bpftrace -q -e "
      BEGIN { @t0 = nsecs; printf(\"TRACING T0_NS %llu\\n\", nsecs); }
      tracepoint:filemap:mm_filemap_add_to_page_cache /args->i_ino == $ino/ {
        @a[(nsecs - @t0) / 50000000, args->index / 512] = sum(1 << args->order); }
      tracepoint:filemap:mm_filemap_delete_from_page_cache /args->i_ino == $ino/ {
        @d[(nsecs - @t0) / 50000000, args->index / 512] = sum(1 << args->order); }
      END { delete(@t0); }" > "$D/$name.bt" 2> "$D/$name.bt.err" &
    bt=$!
    for i in $(seq 60); do grep -q TRACING "$D/$name.bt" 2>/dev/null && break; sleep 1; done
    grep -q TRACING "$D/$name.bt" || { echo "bpftrace did not start"; cat "$D/$name.bt.err"; exit 1; }
    # the run's start, to line up with T0_NS (bpftrace's nsecs is the monotonic
    # clock; /proc/uptime is boot time, the same on a VM that never suspends; 10 ms steps)
    awk '{print "run_start_s", $1}' /proc/uptime > "$D/$name.clock"
  fi
  systemd-run --user --wait --pipe --collect -q -p MemoryMax=$mem -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$f" -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 16 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?
  if [ $tr = yes ]; then
    sudo -n pkill -INT -x bpftrace; wait $bt 2>/dev/null
    for i in $(seq 120); do pgrep -x bpftrace > /dev/null || break; sleep 1; done
  fi
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  # The 16-token text, without the newlines llama.cpp adds at the end, must start the 64-token reference.
  ref=$REPO/results/first_grid/$m/nolimit/normal_r1.out
  txt=$(cat "$D/$name.out")
  if [ -n "$txt" ] && [ "$(head -c ${#txt} "$ref")" = "$txt" ]; then o=IDENTICAL_PREFIX; else o=DIFFERENT; fi
  echo "$(date +%T) $name exit=$ec inode=$ino eval=\"$ms\" output=$o trace_lines=$(wc -l < "$D/$name.bt" 2>/dev/null || echo 0)" | tee "$D/$name.done"
}

for spec in "3b 50 none" "3b 75 none" "8b 50 none" "3b 50 sequential" "8b 50 sequential" "3b 50 random"; do
  set -- $spec
  run $1 $2 $3 yes
  run $1 $2 $3 no
done
date
echo ALL DONE
