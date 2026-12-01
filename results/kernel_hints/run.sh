#!/bin/bash
# E14: the hints baseline (D-73, promised in the proposal as D-03). Can kernel
# hints that follow the pager's plan get its gain without userfaultfd?
# 50% limit, both models, 3 shuffled rounds of:
#   normal t4               unmodified llama.cpp (its own hints only)
#   cb t4                   layer callback, no hints (cost of the callback)
#   random t4, sequential t4  whole-mapping madvise
#   pin t4, pin t3          mlock what the pager keeps; kernel pages the rest
#   stream t4, stream t3    pin + WILLNEED next streamed layer + drop old ones
#   pager t4, pager t3      the pager, for comparison in the same session
# Every run goes through "sudo systemd-run --uid" with LimitMEMLOCK=infinity
# (mlock needs it for pin and stream), so all systems start the same way.
# "bash e14.sh smoke" runs each setting once on 3B with 16 tokens, to check it works.
# Logs stay in ~/e14 (or ~/e14_smoke) on the VM and are copied to the repo from the Mac.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/kernel_hints}"   # where results are saved (reproduce.sh sets this)
set -u
export LC_ALL=C
B=~/llama.cpp/build/bin/llama-completion
MODE=${1:-full}
D=~/e14; [ "$MODE" = smoke ] && D=~/e14_smoke
mkdir -p "$D"

cmp -s $REPO/pager/llama-pager.cpp ~/llama.cpp/src/llama-pager.cpp || { echo "llama-pager.cpp differs from the repo"; exit 1; }
cmp -s $REPO/pager/llama-pager.h   ~/llama.cpp/src/llama-pager.h   || { echo "llama-pager.h differs from the repo"; exit 1; }
[ $B -nt ~/llama.cpp/src/llama-pager.cpp ] || { echo "the build is older than llama-pager.cpp"; exit 1; }
hostname; uname -r; nproc; date

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }

run() {  # model, system, threads, round, tokens
  m=$1; sys=$2; t=$3; r=$4; n=$5; name=${m}_${sys}_t${t}_r$r
  [ -f "$D/$name.done" ] && return 0
  case $m in
    3b) budget=962;  mem=1128M ;;
    8b) budget=2346; mem=2525M ;;
  esac
  case $sys in
    normal) envs=() ;;
    pager)  envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=$budget) ;;
    *)      envs=(LLAMA_HINTS=$sys LLAMA_PAGER_BUDGET_MB=$budget) ;;
  esac
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd); t0=$(date +%s)
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" \
    -p MemoryMax=$mem -p MemorySwapMax=0 -p LimitMEMLOCK=infinity -p RuntimeMaxSec=1800 \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$(mf $m)" -no-cnv -c 512 -ngl 0 -t $t --temp 0 --no-repack -n $n -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  ref=$REPO/results/first_grid/$m/nolimit/normal_r1.out   # 64 tokens
  if [ "$n" = 64 ]; then
    if [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  else
    # Shorter run: its text, without the newlines llama.cpp adds at the end, must start the reference.
    txt=$(cat "$D/$name.out")
    if [ -n "$txt" ] && [ "$(head -c ${#txt} "$ref")" = "$txt" ]; then o=IDENTICAL_PREFIX; else o=DIFFERENT; fi
  fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  hl=$(grep -oE "locked [0-9.]+ MB[^\"]*|failed calls: [0-9]+" "$D/$name.err" | tr '\n' ' ')
  echo "$(date +%T) $name exit=$ec seconds=$(( $(date +%s) - t0 )) read_MB=$(( (b - a) / 1024 )) eval=\"$ms\" output=$o peak_KB=$peak $hl" | tee "$D/$name.done"
}

SETTINGS="normal:4 cb:4 random:4 sequential:4 pin:4 pin:3 stream:4 stream:3 pager:4 pager:3"
if [ "$MODE" = smoke ]; then
  for s in $SETTINGS; do run 3b "${s%%:*}" "${s##*:}" 1 16; done
else
  for m in 8b 3b; do
    for r in 1 2 3; do
      for s in $(printf '%s\n' $SETTINGS | shuf); do run $m "${s%%:*}" "${s##*:}" $r 64; done
    done
  done
fi
date
echo ALL DONE
