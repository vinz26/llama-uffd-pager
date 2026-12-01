#!/bin/bash
# E16: the inputs to the proposal's lower bound on time per token (D-75):
#   bound = max(compute time, bytes streamed per token / read speed)
# 1. Read speed of the model file with fio, cache cleared before each job:
#    O_DIRECT 8 MiB reads with 1 and 3 jobs (one and three pager workers),
#    and buffered 8 MiB reads with 1 job (the page-cache path). 20 s each.
# 2. Compute time with no limit (all weights in memory): unmodified llama.cpp
#    with -t 3 and -t 4, both models, 5 shuffled rounds, "Hello", 64 tokens.
# Bytes streamed per token come from the pager's own plan and counters (E14).
# Logs stay in ~/e16 on the VM and are copied to the repo from the Mac.
REPO="$(cd "$(dirname "$0")/../.." && pwd)"   # this repository, found from where this script is
RESULTS_DIR="${RESULTS_DIR:-$REPO/results/lower_bound}"   # where results are saved (reproduce.sh sets this)
set -u
export LC_ALL=C
B=~/llama.cpp/build/bin/llama-completion
D=~/e16; mkdir -p "$D"
hostname; uname -r; fio --version; date

mf() { case $1 in
  3b) echo ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf ;;
  8b) echo ~/models/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf ;;
esac; }

fio_job() {  # name, direct (0|1), jobs
  [ -f "$D/fio_$1.json" ] && return 0
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'
  fio --name="$1" --filename="$(mf 8b)" --readonly --rw=read --bs=8M --ioengine=psync \
      --direct=$2 --numjobs=$3 --offset_increment=1536M --time_based --runtime=20 \
      --group_reporting --output-format=json > "$D/fio_$1.json" 2> "$D/fio_$1.err"
  echo "$(date +%T) fio $1: $(python3 -c "import json;j=json.load(open('$D/fio_$1.json'));print(round(j['jobs'][0]['read']['bw_bytes']/1e6),'MB/s')")"
}
fio_job direct_1job 1 1
fio_job direct_3jobs 1 3
fio_job buffered_1job 0 1

run() {  # model, threads, round
  name=${1}_t$2_r$3
  [ -f "$D/$name.done" ] && return 0
  sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'
  sudo -n systemd-run --wait --pipe --collect -q --uid="$(id -u)" -p RuntimeMaxSec=1800 \
    /usr/bin/time -v "$B" -m "$(mf $1)" -no-cnv -c 512 -ngl 0 -t $2 --temp 0 --no-repack -n 64 -p Hello \
    > "$D/$name.out" 2> "$D/$name.err" < /dev/null
  ec=$?
  ms=$(grep " eval time" "$D/$name.err" | grep -v prompt | grep -oE "[0-9.]+ ms per token")
  echo "$(date +%T) $name exit=$ec eval=\"$ms\"" | tee "$D/$name.done"
}
for r in 1 2 3 4 5; do
  printf '%s\n' "3b 3" "3b 4" "8b 3" "8b 4" | shuf | while read -r m t; do run $m $t $r; done
done
date
echo ALL DONE
