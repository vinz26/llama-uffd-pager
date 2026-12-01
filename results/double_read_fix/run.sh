#!/bin/bash
# E20: the fix for ranges read twice (D-78, O-12) and the late-load drop (D-79).
# One build with both fixes; LLAMA_PAGER_DEDUP=0 turns the first one off, so
# old and new behaviour run in the same session on the same machine.
#   A. 3B at 50% (A3's setup): pager -t 3 with 1, 2 and 3 workers, dedup on/off,
#      and unmodified llama.cpp -t 4. A3 read 94.5 GB with 1 worker, 85 with 2,
#      77 with 3, for 76 GB installed.
#   B. 8B at 50%: pager -t 3 with 1 and 3 workers, dedup on/off, and unmodified -t 4.
#   C. 8B at 50% with disk reads capped at 500 MB/s (E6's setup): pager -t 3,
#      3 workers, dedup on/off. E6 found the pager reads more under a cap
#      (128 GB with no cap, 141 GB at 500 MB/s); this tests whether it was this.
# 5 rounds; each round runs every setting once, in shuffled order.
# All runs start through sudo systemd-run --uid (needed for the disk cap, D-71).
# Logs stay in ~/e20 on the VM; copy them to the repo from the Mac (D-50).
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/double_read_fix}"   # where results are saved (reproduce.sh sets this)
set -u
export LC_ALL=C
B=~/llama.cpp/build/bin/llama-completion
D=~/e20; mkdir -p "$D"
for s in llama-pager.h llama-pager.cpp; do
  cmp -s $REPO/pager/$s ~/llama.cpp/src/$s || { echo "$s differs from the repo"; exit 1; }
  [ $B -nt ~/llama.cpp/src/$s ] || { echo "the build is older than $s"; exit 1; }
done
grep -q LLAMA_PAGER_DEDUP ~/llama.cpp/src/llama-pager.cpp || { echo "the installed pager has no LLAMA_PAGER_DEDUP"; exit 1; }
cp ~/llama.cpp/src/llama-pager.h ~/llama.cpp/src/llama-pager.cpp "$D/"   # the exact code this ran with

mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }
DEV=$(findmnt -no SOURCE --target "$(mf 8b)")
hostname; uname -r; date; echo "device: $DEV"
vm() { awk -v k="$1" '$1 == k { print $2 }' /proc/vmstat; }

# One run. setting = model:system:workers:dedup:cap, for example 3b:pager:1:0:none.
# system is pager or normal; normal ignores workers and dedup.
run() {
  IFS=: read -r m sys w dd cap <<< "$1"; r=$2
  case $sys in
    pager)  name=${m}_pager_w${w}_d${dd}_${cap}_r$r; t=3
            envs=(LLAMA_PAGER=1 LLAMA_PAGER_WORKERS=$w LLAMA_PAGER_DEDUP=$dd) ;;
    normal) name=${m}_normal_${cap}_r$r; t=4; envs=() ;;
  esac
  [ -f "$D/$name.done" ] && return 0
  case $m in
    3b) budget=962;  mem=1128M ;;
    8b) budget=2346; mem=2525M ;;
  esac
  [ $sys = pager ] && envs+=(LLAMA_PAGER_BUDGET_MB=$budget)
  capp=(); [ "$cap" != none ] && capp=(-p "IOReadBandwidthMax=$DEV ${cap}M")
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  rd0=$(vm pgpgin); t0=$(date +%s)
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" \
    -p MemoryMax=$mem -p MemorySwapMax=0 -p LimitMEMLOCK=infinity -p RuntimeMaxSec=1800 "${capp[@]}" \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$(mf $m)" -no-cnv -c 512 -ngl 0 -t $t --temp 0 --no-repack \
    -n 64 -p Hello > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  ref=$REPO/results/first_grid/$m/nolimit/normal_r1.out
  if [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  inst=$(grep -oE "MB installed: [0-9]+" "$D/$name.err" | grep -oE '[0-9]+$')
  skip=$(grep -oE "queued ranges a fault read first: [0-9]+" "$D/$name.err" | grep -oE '[0-9]+$')
  late=$(grep -oE "dropped after a late load: [0-9]+" "$D/$name.err" | grep -oE '[0-9]+$')
  echo "$(date +%T) $name exit=$ec seconds=$(( $(date +%s) - t0 )) read_MB=$(( ($(vm pgpgin) - rd0) / 1024 ))" \
       "installed_MB=${inst:-} eval=\"$ms\" output=$o peak_KB=${peak:-} skipped=${skip:-} late_drops=${late:-}" \
       | tee "$D/$name.done"
}

SETTINGS="
3b:pager:1:1:none 3b:pager:1:0:none
3b:pager:2:1:none 3b:pager:2:0:none
3b:pager:3:1:none 3b:pager:3:0:none
3b:normal:-:-:none
8b:pager:1:1:none 8b:pager:1:0:none
8b:pager:3:1:none 8b:pager:3:0:none
8b:normal:-:-:none
8b:pager:3:1:500  8b:pager:3:0:500
"
for r in 1 2 3 4 5; do
  for s in $(printf '%s\n' $SETTINGS | shuf); do run "$s" "$r"; done
done
date
echo ALL DONE
