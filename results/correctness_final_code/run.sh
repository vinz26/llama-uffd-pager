#!/bin/bash
# E17: correctness of the final code (D-70 split, D-73 hints, D-74 placement
# option) on the five prompts beyond "Hello" from E3 and E10, 128 tokens.
# Per model and prompt: unmodified with no limit (the reference), then the
# pager at the 25% and 50% limits and the full hints baseline (stream) at 50%.
# Each must produce exactly the reference's text. Same flags as E3/E10 (-t 4;
# long prompts use small batches so the prompt is processed in several passes).
# All runs start through sudo systemd-run --uid with LimitMEMLOCK=infinity.
# Logs stay in ~/e17 on the VM and are copied to the repo from the Mac.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/correctness_final_code}"   # where results are saved (reproduce.sh sets this)
set -u
export LC_ALL=C
B=~/llama.cpp/build/bin/llama-completion
D=~/e17; mkdir -p "$D"
for s in llama-pager.h llama-pager.cpp; do
  cmp -s $REPO/pager/$s ~/llama.cpp/src/$s || { echo "$s differs from the repo"; exit 1; }
  [ $B -nt ~/llama.cpp/src/$s ] || { echo "the build is older than $s"; exit 1; }
done
hostname; uname -r; date

SHORT="Explain in simple terms why a computer needs both memory and a disk."
LONG3="An operating system manages the memory of a computer on behalf of every running program. Each program sees its own private address space, and the kernel maps the pages of that space onto physical memory when they are first touched. When physical memory runs short, the kernel chooses pages to remove, writing changed pages to a swap device and simply dropping unchanged pages that can be read from a file again. Most kernels approximate the least recently used policy, which works well when recent use predicts future use. It works poorly when a program repeatedly reads a large region in order and the region is larger than memory, because the page removed is often the page needed soon. Describe one way a program could use its knowledge of its own access pattern to do better than this policy."
CODE="Write a C function that reverses a singly linked list, and explain how it works."
LIST="List five differences between a process and a thread, with one sentence for each."
LONG10="A file system turns a disk, which only knows how to read and write numbered blocks, into the named files and folders that people use every day. To do this it keeps several kinds of records on the disk itself. A superblock describes the whole file system: its size, the size of its blocks, and where the other records begin. A table of inodes describes each file: its owner, its permissions, its size, the times it was changed, and the list of blocks that hold its contents. Folders are files too, holding pairs of names and inode numbers. A bitmap or a free list records which blocks are still unused. Because a crash can stop the computer in the middle of an update, leaving these records in disagreement, many file systems keep a journal. Before changing the records in place, the file system writes a description of the change to the journal, and after a crash it replays or discards the unfinished entries. Caches in memory hold recently used blocks, so that repeated reads do not go to the disk, and changes are written back later in larger groups. Explain why writing the journal first makes recovery after a crash possible, and what the cost of this approach is."

mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }

run() {  # model, prompt name, setting (ref|p25|p50|s50)
  m=$1; pn=$2; set=$3; name=${m}_${pn}_$set
  [ -f "$D/$name.done" ] && return 0
  extra=()
  case $pn in
    short)  prompt=$SHORT ;;
    long3)  prompt=$LONG3; extra=(-b 64) ;;
    code)   prompt=$CODE ;;
    list)   prompt=$LIST ;;
    long10) prompt=$LONG10; extra=(-b 32) ;;
  esac
  case $m in 3b) b25=481; b50=962; l25=647M; l50=1128M ;; 8b) b25=1173; b50=2346; l25=1352M; l50=2525M ;; esac
  mem=infinity; envs=()
  case $set in
    p25) mem=$l25; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=$b25) ;;
    p50) mem=$l50; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=$b50) ;;
    s50) mem=$l50; envs=(LLAMA_HINTS=stream LLAMA_PAGER_BUDGET_MB=$b50) ;;
  esac
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" \
    -p MemoryMax=$mem -p MemorySwapMax=0 -p LimitMEMLOCK=infinity -p RuntimeMaxSec=1800 \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$(mf $m)" -no-cnv -c 512 -ngl 0 -t 4 --temp 0 \
    --no-repack -n 128 "${extra[@]}" -p "$prompt" > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?
  ref=$D/${m}_${pn}_ref.out
  if [ -s "$ref" ] && [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  # The earlier experiments' reference for the same prompt (E3 or E10), if any.
  old=""
  case $pn in short|long3) old=$REPO/results/correctness_long_prompts/${m}_${pn/long3/long}_ref.out ;;
              code|list|long10) old=$REPO/results/correctness_more_prompts/runs/${m}_${pn/long10/long}_ref.out ;; esac
  if [ -s "$old" ] && cmp -s "$old" "$D/$name.out"; then e=SAME; else e=DIFF; fi
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  ptok=$(grep "prompt eval time" "$D/$name.err" | grep -oE "/ +[0-9]+ tokens" | grep -oE "[0-9]+")
  echo "$(date +%T) $name exit=$ec prompt_tokens=$ptok bytes=$(wc -c < "$D/$name.out") eval=\"$t\" output=$o earlier_ref=$e" | tee "$D/$name.done"
}

for m in 3b 8b; do
  for pn in short long3 code list long10; do
    for set in ref p50 p25 s50; do run $m $pn $set; done
  done
done
date
echo ALL DONE
