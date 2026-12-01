#!/bin/bash
# Reproduce the results in our report. Run setup.sh first.
#
#   bash reproduce.sh list                      every experiment, the part of the report it backs, its run time
#   bash reproduce.sh check                     a ten-minute check of the main result (3B model, 50% limit)
#   bash reproduce.sh <experiment>              run one experiment, then summarize it
#   bash reproduce.sh summarize <experiment>    summarize an experiment that has already run
#
# Your results go to ~/reproduced/<experiment>/. Ours stay in results/<experiment>/,
# so you can compare your summary.txt with ours. The experiments need passwordless
# sudo, and most need the 8B model (WITH_8B=1 bash setup.sh). Long experiments take
# hours, so start them inside tmux. An experiment that stops can be started again:
# it skips the runs that have finished.

set -uo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
OUT_ROOT="${OUT_ROOT:-$HOME/reproduced}"
BIN=~/llama.cpp/build/bin/llama-completion
MODEL_3B=~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf
MODEL_8B=~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf

# experiment | part of the report | run time on our machines | where its run script keeps its runs (under ~) | how it is summarized | what it shows
EXPERIMENTS="final_grid|Figure 5, Tables 4, 6, 9 and 10|4.2 h|e19|script|Speed with and without the pager, and with swap and kernel hints, at every memory limit. The main result.
double_read_fix|Tables 8 and 15|1.6 h|e20|script|The gain from no longer reading the same part of the model file twice.
ideas_one_at_a_time|Figure 6|0.4 h|e2_versions|log|How much each of the pager's ideas helps, turned on one at a time.
correctness_final_code|Table 8|1.0 h|e17|script|Whether the final pager writes exactly the same text as unmodified llama.cpp, on five prompts.
correctness_more_prompts|Table 8|0.6 h|e10_prompts|log|Whether the pager writes exactly the same text as unmodified llama.cpp, on three new prompts.
correctness_long_prompts|Table 8|0.4 h|e3_correctness|log|Whether the pager writes exactly the same text as unmodified llama.cpp, on longer answers.
first_grid|Table 8|several hours|grid|grid|Our first comparison of llama.cpp with and without the pager, and with swap, at every limit.
page_fault_wait|Table 11|0.3 h|e15|script|How long llama.cpp's threads wait for parts of the model to arrive from disk.
kernel_hints|Table 12|1.3 h|e14|script|Whether Linux can match the pager if llama.cpp only gives it hints.
lower_bound|Table 13|0.1 h|e16|script|The fastest llama.cpp could possibly run here, and how far the pager is from it.
slow_disk_3b|Table 14|0.6 h|e5_slow_disk|log|Whether the pager still helps on a slower disk (3B model).
slow_disk_8b|Table 14|1.1 h|e6_8b_slow_disk|log|Whether the pager still helps on a slower disk (8B model).
huge_pages|Table 16|3 min|-|bench|Whether large 2 MB memory pages make reading the model faster.
page_cache_trace|Sections 1.1 and 3.5|0.1 h|e13|trace|Which parts of the model Linux keeps and throws out, without the pager.
thread_counts|Section 3.1|1.0 h|e9|log|Whether 3 or 4 compute threads is faster, with and without the pager.
read_size|Section 3.4|under 1 h|a1|log|How large each of the pager's disk reads should be.
worker_count|Section 3.4|under 1 h|a3|log|How many reader threads the pager needs.
pin_placement|Section 3.8|0.4 h|e18|script|Whether the layers kept in memory should be spread out or bunched together.
no_limit|Section 3.9|0.2 h|e8_overhead|log|Whether the pager slows llama.cpp down when the model fits in memory."

die() { echo "reproduce.sh: $*" >&2; exit 1; }

lookup() {  # experiment name -> sets REPORT, TIME, RUNS, HOW
  local line
  line=$(printf '%s\n' "$EXPERIMENTS" | grep "^$1|") || die "no experiment called '$1'. Run: bash reproduce.sh list"
  IFS='|' read -r _ REPORT TIME RUNS HOW DESC <<< "$line"
}

list() {
  printf '%s\n' "$EXPERIMENTS" | while IFS='|' read -r name report time _ _ desc; do
    printf '%s  (%s, %s)\n    %s\n\n' "$name" "$report" "$time" "$desc"
  done
  echo "Run one with: bash reproduce.sh <experiment>"
  echo "Each experiment's folder in results/ has a README.md that explains it."
}

needs() {  # stop early, with a clear message, if the machine is not ready
  sudo -n true 2> /dev/null || die "the experiments need passwordless sudo (sudo -n true failed)"
  [ -x "$BIN" ] || die "$BIN is missing. Run setup.sh first."
  [ -s "$MODEL_3B" ] || die "$MODEL_3B is missing. Run setup.sh first."
  if [ "${1:-}" = 8b ] && [ ! -s "$MODEL_8B" ]; then
    die "this experiment needs the 8B model. Run: WITH_8B=1 bash setup.sh"
  fi
}

check() {  # unmodified llama.cpp and the pager on 3B at the 50% limit
  needs
  local d=$OUT_ROOT/check ref=$REPO/results/first_grid/3b/nolimit/normal_r1.out
  local -A ms_of
  mkdir -p "$d"
  echo "Running unmodified llama.cpp, then the pager, on the 3B model at the 50% memory limit."
  for sys in unmodified pager; do
    local t=4 envs=()
    [ $sys = pager ] && { t=3; envs=(LLAMA_PAGER=1 LLAMA_PAGER_BUDGET_MB=962); }
    sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'
    sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" -p MemoryMax=1128M -p MemorySwapMax=0 \
      env "${envs[@]}" "$BIN" -m "$MODEL_3B" -no-cnv -c 512 -ngl 0 -t $t --temp 0 --no-repack -n 64 -p Hello \
      > "$d/$sys.out" 2> "$d/$sys.err" < /dev/null
    local ms
    ms=$(grep " eval time" "$d/$sys.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token" | grep -oE "^[0-9.]+")
    [ -n "$ms" ] || die "the $sys run failed. See $d/$sys.err"
    if cmp -s "$ref" "$d/$sys.out"; then o="identical to the reference output"; else o="DIFFERENT from the reference output"; fi
    printf '%-11s %8s ms per token, %s\n' "$sys" "$ms" "$o"
    ms_of[$sys]=$ms
  done
  awk -v a="${ms_of[unmodified]}" -v b="${ms_of[pager]}" 'BEGIN { printf "Speedup: %.2fx. On our machine it was 3.27x (1,081 against 331 ms per token).\n", a / b }'
  echo "Outputs and logs: $d"
}

run_experiment() {  # name
  local name=$1 dir=$REPO/results/$1 out=$OUT_ROOT/$1
  lookup "$name"
  [ -f "$dir/run.sh" ] || [ "$HOW" = grid ] || die "no run script in $dir"
  if grep -q "8b\|8B" "$dir/run.sh" 2> /dev/null || [ "$HOW" = grid ]; then needs 8b; else needs; fi
  mkdir -p "$out"
  echo "Running $name: $DESC"
  echo "It backs $REPORT in the report. On our machine it took $TIME."
  echo "Progress is logged to $out/run.log"
  case $HOW in
    grid)  GRID=~/grid OUT=$out/runs bash "$REPO/scripts/run_grid.sh" 2>&1 | tee "$out/run.log" ;;
    bench) mkdir -p ~/plb
           gcc -O3 -march=native -pthread -o ~/plb/page_layout_bench "$REPO/tests/page_layout_bench.c" || die "could not build the benchmark"
           bash "$dir/run.sh" 2>&1 | tee "$out/bench.log" ;;
    *)     if [ "$name" = final_grid ]; then
             local free
             free=$(( $(awk '/^SwapFree:/ {print $2}' /proc/meminfo) / 1024 ))
             [ "$free" -ge 3800 ] || echo "Note: only $free MB of free swap. The swap runs on 8B at 25% and 50% need about 3.8 GB and will be skipped. See the README."
           fi
           RESULTS_DIR=$out bash "$dir/run.sh" 2>&1 | tee "$out/run.log" ;;
  esac
  summarize "$name"
}

summarize() {  # name
  local name=$1 dir=$REPO/results/$1 out=$OUT_ROOT/$1
  lookup "$name"
  mkdir -p "$out"
  case $HOW in
    script) [ -d ~/"$RUNS" ] || die "no runs in ~/$RUNS. Run the experiment first."
            mkdir -p "$out/runs"; cp -r ~/"$RUNS"/. "$out/runs/"
            python3 "$dir/summarize.py" "$out" && cat "$out/summary.txt" ;;
    log)    [ -s "$out/run.log" ] || die "no $out/run.log. Run the experiment first."
            python3 "$REPO/scripts/summarize_log.py" "$out/run.log" | tee "$out/summary.txt" ;;
    trace)  [ -d ~/"$RUNS" ] || die "no runs in ~/$RUNS. Run the experiment first."
            mkdir -p "$out/runs"; cp -r ~/"$RUNS"/. "$out/runs/"
            python3 "$dir/summarize.py" "$out/runs" | tee "$out/summary.txt" ;;
    grid)   python3 "$REPO/scripts/collect.py" "$out/runs" "$out/grid.csv" | tee "$out/summary.txt" ;;
    bench)  [ -s "$out/bench.log" ] || die "no $out/bench.log. Run the experiment first."
            python3 "$dir/summarize.py" "$out" ;;
  esac
  case $name in
    final_grid|ideas_one_at_a_time) python3 "$REPO/scripts/make_charts.py" "$OUT_ROOT" ;;
  esac
  echo
  echo "Your summary: $out/summary.txt"
  echo "Ours:         results/$name/summary.txt"
}

case "${1:-}" in
  ""|-h|--help|help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//' ;;
  list)      list ;;
  check)     check ;;
  summarize) [ -n "${2:-}" ] || die "which experiment? Run: bash reproduce.sh list"; summarize "$2" ;;
  *)         run_experiment "$1" ;;
esac
