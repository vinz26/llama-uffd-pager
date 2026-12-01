#!/bin/bash
# E3: correctness beyond "Hello". Two other prompts, 128 tokens, both models.
# Each pager run at the 25% and 50% limits must match the unmodified no-limit run
# with the same flags. The long prompt uses -b 64, so it fills in several batches
# and each batch reads every layer.
# Uses sudo only to clear the page cache before each run.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/correctness_long_prompts}"   # where results are saved (reproduce.sh sets this)
cd ~/llama.cpp || exit 1
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=$HOME/llama.cpp/build/bin/llama-completion
D=~/e3_correctness; mkdir -p "$D"

SHORT="Explain in simple terms why a computer needs both memory and a disk."
LONG="An operating system manages the memory of a computer on behalf of every running program. Each program sees its own private address space, and the kernel maps the pages of that space onto physical memory when they are first touched. When physical memory runs short, the kernel chooses pages to remove, writing changed pages to a swap device and simply dropping unchanged pages that can be read from a file again. Most kernels approximate the least recently used policy, which works well when recent use predicts future use. It works poorly when a program repeatedly reads a large region in order and the region is larger than memory, because the page removed is often the page needed soon. Describe one way a program could use its knowledge of its own access pattern to do better than this policy."

hostname; uname -r; date

model_file() { case $1 in
    3b) echo "$HOME/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf" ;;
    8b) echo "$HOME/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf" ;;
esac; }

run() {  # model, prompt name, setting
  m=$1; pn=$2; set=$3; name=${m}_${pn}_$set
  [ -f "$D/$name.done" ] && return 0
  case $pn in
    short) prompt=$SHORT; extra="" ;;
    long)  prompt=$LONG;  extra="-b 64" ;;
  esac
  mem=infinity; envs=()
  case $m/$set in
    3b/p25) mem=647M;  envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=481) ;;
    3b/p50) mem=1128M; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962) ;;
    8b/p25) mem=1352M; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=1173) ;;
    8b/p50) mem=2525M; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=2346) ;;
  esac
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
  systemd-run --user --wait --pipe --collect -q -p MemoryMax=$mem -p MemorySwapMax=0 \
    env "${envs[@]}" /usr/bin/time -v "$B" -m "$(model_file "$m")" -no-cnv -c 512 -ngl 0 -t 4 --temp 0 \
    --no-repack -n 128 $extra -p "$prompt" > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?
  ref=$D/${m}_${pn}_ref.out
  if [ -s "$ref" ] && [ -s "$D/$name.out" ] && cmp -s "$ref" "$D/$name.out"; then o=IDENTICAL; else o=DIFFERENT; fi
  t=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  echo "$(date +%T) $name exit=$ec bytes=$(wc -c < "$D/$name.out") eval=\"$t\" output=$o" | tee "$D/$name.done"
  # Save to the network drive after every run, in case this machine is lost.
  mkdir -p "$RESULTS_DIR"
  cp "$D/$name".* "$RESULTS_DIR/"
}

for m in 3b 8b; do
  for pn in short long; do
    run "$m" "$pn" ref
    run "$m" "$pn" p50
    run "$m" "$pn" p25
  done
done

mkdir -p "$RESULTS_DIR"
cp "$D"/* "$RESULTS_DIR/" && echo "copied to $RESULTS_DIR"
date
echo ALL DONE
