#!/bin/bash
# Run the experiment grid. Safe to restart: runs that already finished are skipped.
#
#   nohup bash scripts/run_grid.sh > ~/grid.log 2>&1 &
#
# Settings can be changed from the environment, for example a pilot:
#   RUNS=1 GRID=~/pilot bash scripts/run_grid.sh
#
# Each run is saved as <model>/<limit>/<system>_r<k>.{out,err,meta}, in $GRID and
# copied to results/ in the repo. The .meta file is written last, so a run with a
# .meta file is finished. A swap run is skipped, and picked up by a restart, if the
# machine doesn't have enough free swap for it.
# Uses sudo only to clear the page cache before each run.

GRID=${GRID:-$HOME/grid}
RUNS=${RUNS:-3}
MODELS=${MODELS:-"3b 8b"}
LIMITS=${LIMITS:-"25 50 75 100"}
SYSTEMS=${SYSTEMS:-"normal swap pager"}
TOKENS=${TOKENS:-64}
PROMPT=${PROMPT:-Hello}
MAX_SECONDS=${MAX_SECONDS:-1800}

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT=${OUT:-$REPO/results/$(basename "$GRID")}
BIN=$HOME/llama.cpp/build/bin/llama-completion
export XDG_RUNTIME_DIR=/run/user/$(id -u)

# region_MB: the whole file. nonweight_MB: peak memory with the pager and no budget,
# minus the MB installed, measured on this machine with the current code.
model_file() { case $1 in
    3b) echo "$HOME/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf" ;;
    8b) echo "$HOME/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf" ;;
esac; }
region_mb()    { case $1 in 3b) echo 1925 ;; 8b) echo 4692 ;; esac; }
nonweight_mb() { case $1 in 3b) echo 166  ;; 8b) echo 179  ;; esac; }

vm() { awk -v k="$1" '$1 == k { print $2 }' /proc/vmstat; }

run_one() {  # model limit system round
    local m=$1 pct=$2 sys=$3 r=$4
    local d=$GRID/$m/$pct name=${3}_r$4
    [ -f "$d/$name.meta" ] && return 0
    mkdir -p "$d"

    local region budget limit swap=0 mem=infinity
    region=$(region_mb "$m")
    local flags="-m $(model_file "$m") -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n $TOKENS -p $PROMPT"
    local envs=()
    if [ "$pct" != nolimit ]; then
        budget=$(( region * pct / 100 ))
        limit=$(( budget + $(nonweight_mb "$m") ))
        mem=${limit}M
    fi
    case $sys in
        pager)
            envs=(LLAMA_PAGER=1)
            [ "$pct" != nolimit ] && envs+=(LLAMA_PAGER_BUDGET_MB=$budget)
            ;;
        swap)
            flags="$flags --load-mode none"
            swap=infinity
            local swap_free
            swap_free=$(( $(awk '/^SwapFree:/ { print $2 }' /proc/meminfo) / 1024 ))
            if [ "$swap_free" -lt $(( region - budget + 200 )) ]; then
                echo "SKIP $m/$pct/$name: needs $(( region - budget + 200 )) MB of free swap, have $swap_free"
                return 0
            fi
            ;;
    esac

    sync
    sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches' || { echo "could not clear the cache"; exit 1; }
    local rd0 si0 so0 t0 ec
    rd0=$(vm pgpgin); si0=$(vm pswpin); so0=$(vm pswpout); t0=$(date +%s)
    systemd-run --user --wait --pipe --collect -q \
        -p MemoryMax=$mem -p MemorySwapMax=$swap -p RuntimeMaxSec=$MAX_SECONDS \
        env "${envs[@]}" /usr/bin/time -v "$BIN" $flags \
        > "$d/$name.out" 2> "$d/$name.err" < /dev/null
    ec=$?
    {
        echo "exit=$ec"
        echo "seconds=$(( $(date +%s) - t0 ))"
        echo "read_mb=$(( ($(vm pgpgin) - rd0) / 1024 ))"
        echo "swapin_pages=$(( $(vm pswpin) - si0 ))"
        echo "swapout_pages=$(( $(vm pswpout) - so0 ))"
        echo "memory_limit=$mem"
        echo "budget_mb=${budget:-}"
        echo "host=$(hostname)"
        echo "kernel=$(uname -r)"
        echo "finished=$(date -Is)"
    } > "$d/$name.meta"

    mkdir -p "$OUT/$m/$pct"
    cp "$d/$name".* "$OUT/$m/$pct/"
    echo "$(date +%T) $m/$pct/$name exit=$ec $(grep ' eval time' "$d/$name.err" | grep -v prompt | grep -oE '[0-9.]+ ms per token')"
}

# Every result must come from the code in the repo.
for source in llama-pager.h llama-pager.cpp; do
    if ! cmp -s "$REPO/pager/$source" "$HOME/llama.cpp/src/$source"; then
        echo "src/$source differs from the repo: run pager/apply_pager_patch.py and rebuild first"; exit 1
    fi
    [ "$BIN" -nt "$HOME/llama.cpp/src/$source" ] || { echo "the build is older than $source: rebuild first"; exit 1; }
done

mkdir -p "$GRID" "$OUT"
cp "$REPO/pager/llama-pager.h" "$REPO/pager/llama-pager.cpp" "$OUT/"
hostname; uname -r; date

# The reference output for each model comes first.
for m in $MODELS; do run_one "$m" nolimit normal 1; done

for r in $(seq 1 "$RUNS"); do
    {
        for m in $MODELS; do
            echo "$m nolimit normal $r"
            echo "$m nolimit pager $r"
            for pct in $LIMITS; do
                for sys in $SYSTEMS; do echo "$m $pct $sys $r"; done
            done
        done
    } | shuf > "$GRID/order_r$r.txt"
    while read -r m pct sys k; do run_one "$m" "$pct" "$sys" "$k"; done < "$GRID/order_r$r.txt"
done
date
echo ALL DONE
