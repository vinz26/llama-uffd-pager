#!/bin/bash
# E12: does the split source (D-70) behave and perform like the code the
# results were measured with? One machine, one session (D-71).
#   Part 1, no limit, both models: unmodified, old pager, new pager, -t 4.
#           Each output must match this machine's unmodified output; we also
#           record whether that matches the grid's reference output.
#   Part 2, 50% limit, both models, 5 shuffled rounds: unmodified -t 4,
#           old pager -t 3, new pager -t 3 (E9's best-vs-best settings).
# "old" = ~/llama.cpp-old built with E9's header-only llama-pager.h (the code
# behind every result so far); "new" = ~/llama.cpp built by setup.sh from
# pager/llama-pager.h + pager/llama-pager.cpp.
# Logs stay in ~/e12 on the VM and are copied to the repo from the Mac.
# Uses sudo only to clear the page cache before each run.
set -u
export XDG_RUNTIME_DIR=/run/user/$(id -u)
REPO=~/llama-uffd-pager
NEW=~/llama.cpp; OLD=~/llama.cpp-old
D=~/e12; mkdir -p "$D"

cmp -s $REPO/pager/llama-pager.cpp $NEW/src/llama-pager.cpp || { echo "new build: llama-pager.cpp differs from the repo"; exit 1; }
cmp -s $REPO/pager/llama-pager.h   $NEW/src/llama-pager.h   || { echo "new build: llama-pager.h differs from the repo"; exit 1; }
cmp -s $REPO/results/e9_headline/llama-pager.h $OLD/src/llama-pager.h || { echo "old build: not E9's llama-pager.h"; exit 1; }
[ ! -e $OLD/src/llama-pager.cpp ] || { echo "old build should be header-only"; exit 1; }
for b in $NEW $OLD; do
  [ $b/build/bin/llama-completion -nt $b/src/llama-pager.h ] || { echo "$b: build is older than llama-pager.h"; exit 1; }
done
hostname; uname -r; nproc; grep -m1 "model name" /proc/cpuinfo; free -m; date

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }

run() {  # name, model, system (normal|old|new), threads, limit (50|none)
  name=$1; m=$2; sys=$3; t=$4; lim=$5
  [ -f "$D/$name.done" ] && return 0
  case $m/$lim in
    3b/50) budget=962;  mem=1128M ;;
    8b/50) budget=2346; mem=2525M ;;
    */none) budget="";  mem=infinity ;;
  esac
  case $sys in
    normal) B=$NEW/build/bin/llama-completion; envs=() ;;
    old)    B=$OLD/build/bin/llama-completion; envs=(LLAMA_PAGER=1) ;;
    new)    B=$NEW/build/bin/llama-completion; envs=(LLAMA_PAGER=1) ;;
  esac
  if [ "$sys" != normal ] && [ -n "$budget" ]; then envs+=(LLAMA_PAGER_BUDGET_MB=$budget); fi
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  systemd-run --user --wait --pipe --collect -q -p MemoryMax=$mem -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$(mf $m)" -no-cnv -c 512 -ngl 0 -t $t --temp 0 --no-repack -n 64 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  ref=$D/${m}_normal_none.out
  if [ -s "$ref" ] && [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  if cmp -s "$REPO/results/grid/$m/nolimit/normal_r1.out" "$D/$name.out"; then g=SAME; else g=DIFF; fi
  peak=$(grep -oE 'Maximum resident set size \(kbytes\): [0-9]+' "$D/$name.err" | grep -oE '[0-9]+$')
  echo "$(date +%T) $name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$ms\" output=$o grid_ref=$g peak_KB=$peak" | tee "$D/$name.done"
}

# Part 1: correctness with no limit (the unmodified run first: it is the reference)
for m in 3b 8b; do
  for sys in normal old new; do run ${m}_${sys}_none $m $sys 4 none; done
done

# Part 2: speed at the 50% limit
rounds() {  # model, number of rounds
  for r in $(seq 1 $2); do
    printf '%s\n' "normal 4" "old 3" "new 3" | shuf | while read -r sys t; do
      run ${1}_${sys}_t${t}_r$r $1 $sys $t 50
    done
  done
}
rounds 8b 5
rounds 3b 5
date
echo ALL DONE
