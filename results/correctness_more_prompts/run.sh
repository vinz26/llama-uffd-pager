#!/bin/bash
# E10: wider correctness check. Three new prompts (not E3's), 128 tokens, both models.
# Each pager run at the 25% and 50% limits must match the unmodified no-limit run
# with the same flags. The long prompt uses -b 32, so prefill runs in about 10
# batches and each batch reads every layer.
# Uses sudo only to clear the page cache before each run.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/correctness_more_prompts}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=$HOME/llama.cpp/build/bin/llama-completion
D=~/e10_prompts; OUT=$RESULTS_DIR/runs; mkdir -p "$D" "$OUT"

CODE="Write a C function that reverses a singly linked list, and explain how it works."
LIST="List five differences between a process and a thread, with one sentence for each."
LONG="A file system turns a disk, which only knows how to read and write numbered blocks, into the named files and folders that people use every day. To do this it keeps several kinds of records on the disk itself. A superblock describes the whole file system: its size, the size of its blocks, and where the other records begin. A table of inodes describes each file: its owner, its permissions, its size, the times it was changed, and the list of blocks that hold its contents. Folders are files too, holding pairs of names and inode numbers. A bitmap or a free list records which blocks are still unused. Because a crash can stop the computer in the middle of an update, leaving these records in disagreement, many file systems keep a journal. Before changing the records in place, the file system writes a description of the change to the journal, and after a crash it replays or discards the unfinished entries. Caches in memory hold recently used blocks, so that repeated reads do not go to the disk, and changes are written back later in larger groups. Explain why writing the journal first makes recovery after a crash possible, and what the cost of this approach is."

hostname; uname -r; nproc; date
cmp -s "$REPO/pager/llama-pager.h" src/llama-pager.h || { echo "src/llama-pager.h differs from the repo"; exit 1; }

model_file() { case $1 in
    3b) echo "$HOME/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf" ;;
    8b) echo "$HOME/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf" ;;
esac; }

run() {  # model, prompt name, setting
  m=$1; pn=$2; set=$3; name=${m}_${pn}_$set
  [ -f "$D/$name.done" ] && return 0
  extra=""
  case $pn in
    code) prompt=$CODE ;;
    list) prompt=$LIST ;;
    long) prompt=$LONG; extra="-b 32" ;;
  esac
  mem=infinity; envs=()
  case $m/$set in
    3b/p25) mem=647M;  envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=481) ;;
    3b/p50) mem=1128M; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962) ;;
    8b/p25) mem=1352M; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=1173) ;;
    8b/p50) mem=2525M; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=2346) ;;
  esac
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  systemd-run --user --wait --pipe --collect -q -p MemoryMax=$mem -p MemorySwapMax=0 -p RuntimeMaxSec=1800 \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$(model_file "$m")" -no-cnv -c 512 -ngl 0 -t 4 --temp 0 \
    --no-repack -n 128 $extra -p "$prompt" > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?
  ref=$D/${m}_${pn}_ref.out
  if [ -s "$ref" ] && [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  ptok=$(grep "prompt eval time" "$D/$name.err" | grep -oE "/ +[0-9]+ tokens" | grep -oE "[0-9]+")
  echo "$(date +%T) $name exit=$ec prompt_tokens=$ptok bytes=$(wc -c < "$D/$name.out") eval=\"$t\" output=$o" | tee "$D/$name.done"
  cp "$D/$name".* "$OUT/"
}

for m in 3b 8b; do
  for pn in code list long; do
    run "$m" "$pn" ref
    run "$m" "$pn" p50
    run "$m" "$pn" p25
  done
done
cp src/llama-pager.h "$RESULTS_DIR/"
date
echo ALL DONE
