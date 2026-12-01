#!/bin/bash
# P6b: the pager with huge pages (LLAMA_PAGER_HUGE=1) against the pager and unmodified
# llama.cpp, on VCL-4.
#   No limit: 3B and 8B, -t 4 (as the grid) and -t 3 (less OpenMP spin noise, E8),
#             5 shuffled rounds.
#   50% limit: 3B (budget 962, limit 1128) and 8B (budget 2346, limit 2525), -t 4,
#             3 shuffled rounds. Only pinned layers and non-layer tensors become huge.
# Each run is copied to the repo as soon as it finishes.
# Uses sudo only to clear the page cache before each run.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/huge_pages}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=$HOME/llama.cpp/build/bin/llama-completion
D=~/p6b; OUT=$RESULTS_DIR/p6b; mkdir -p "$D" "$OUT"

for m in 3b 8b; do test -s "$REPO/results/first_grid/$m/nolimit/normal_r1.out" || { echo "missing $m reference"; exit 1; }; done
cmp -s "$REPO/pager/llama-pager.h" src/llama-pager.h || { echo "src/llama-pager.h differs from the repo"; exit 1; }
[ "$B" -nt src/llama-pager.h ] || { echo "the build is older than llama-pager.h"; exit 1; }
hostname; uname -r; date; cat /sys/kernel/mm/transparent_hugepage/enabled /sys/kernel/mm/transparent_hugepage/defrag

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
run() {  # setting, system, round
  name=$1_$2_r$3
  [ -f "$D/$name.done" ] && return 0
  t=4; mem=infinity; budget=""
  case $1 in
    3b_*) m=3b; f=Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
    8b_*) m=8b; f=Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
  esac
  case $1 in
    *_t3) t=3 ;;
    3b_50) budget=962;  mem=1128M ;;
    8b_50) budget=2346; mem=2525M ;;
  esac
  envs=""
  case $2 in
    pager) envs="LLAMA_PAGER=1" ;;
    huge)  envs="LLAMA_PAGER=1 LLAMA_PAGER_HUGE=1" ;;
  esac
  [ -n "$budget" ] && [ "$2" != normal ] && envs="$envs LLAMA_PAGER_BUDGET_MB=$budget"
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  systemd-run --user --wait --pipe --collect -q -p MemoryMax=$mem -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env $envs /usr/bin/time -v "$B" -m ~/models/$f -no-cnv -c 512 -ngl 0 -t $t --temp 0 --no-repack -n 64 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s "$D/$name.out" ] && cmp -s "$REPO/results/first_grid/$m/nolimit/normal_r1.out" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  huge=$(grep -oE '[0-9]+ of [0-9]+ blocks' "$D/$name.err")
  echo "$(date +%T) $name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$ms\" output=$o peak_KB=$peak huge=\"$huge\"" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

for r in 1 2 3 4 5; do
  {
    for s in 3b_nolimit 8b_nolimit 3b_nolimit_t3 8b_nolimit_t3; do for y in normal pager huge; do echo "$s $y"; done; done
    if [ $r -le 3 ]; then for s in 3b_50 8b_50; do for y in normal pager huge; do echo "$s $y"; done; done; fi
  } | shuf | while read -r s y; do run "$s" "$y" "$r"; done
done
cp src/llama-pager.h "$OUT/"
date
echo ALL DONE
