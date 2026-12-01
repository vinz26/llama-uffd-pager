#!/bin/bash
# E2: what each idea gained, measured side by side in one session.
# 3B at the 50% limit (budget 962 MB, limit 1128 MB), 3 shuffled rounds.
# The versions are the current code with features turned off by settings, so
# "first" is close to, but not exactly, the code of the first version.
# Uses sudo only to clear the page cache before each run.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/ideas_one_at_a_time}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
M=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
B=$HOME/llama.cpp/build/bin/llama-completion
BASE="-m $M -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p Hello"
S="systemd-run --user --wait --pipe --collect -q -p MemoryMax=1128M -p MemorySwapMax=0"
P="LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962"
REF=$REPO/results/first_grid/3b/nolimit/normal_r1.out
D=~/e2_versions; mkdir -p "$D"

test -s "$REF" || { echo "missing or empty $REF"; exit 1; }
hostname; uname -r; date

settings() { case $1 in
    unmodified) echo "" ;;
    first)      echo "$P LLAMA_PAGER_DIRECT=0 LLAMA_PAGER_CHUNK_KB=256 LLAMA_PAGER_WORKERS=1 LLAMA_PAGER_AHEAD=0" ;;
    direct_8mb) echo "$P LLAMA_PAGER_WORKERS=1 LLAMA_PAGER_AHEAD=0" ;;
    workers_3)  echo "$P LLAMA_PAGER_AHEAD=0" ;;
    ahead)      echo "$P" ;;
esac; }

rd() { awk '/^pgpgin /{print $2}' /proc/vmstat; }
run() {  # version, round
  name=$1_r$2
  [ -f "$D/$name.done" ] && return 0
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  a=$(rd)
  $S env $(settings "$1") /usr/bin/time -v "$B" $BASE > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?; b=$(rd)
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  if [ -s "$D/$name.out" ] && cmp -s "$REF" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  echo "$(date +%T) $name exit=$ec read_MB=$(( (b - a) / 1024 )) eval=\"$t\" output=$o" | tee "$D/$name.done"
  # Save after every run, in case this machine is lost.
  mkdir -p "$RESULTS_DIR"
  cp "$D/$name".* "$RESULTS_DIR/"
}

for r in 1 2 3; do
  for v in $(printf '%s\n' unmodified first direct_8mb workers_3 ahead | shuf); do
    run "$v" "$r"
  done
done

mkdir -p "$RESULTS_DIR"
cp "$D"/* "$RESULTS_DIR/" && echo "copied to $RESULTS_DIR"
date
echo ALL DONE
