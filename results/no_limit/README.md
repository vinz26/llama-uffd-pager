# When the model fits in memory

**In the report:** Section 3.9.

## What it answers

Does the pager cost anything when the whole model fits in memory?

## What it runs

No memory limit, both models, 5 rounds in shuffled order: unmodified llama.cpp, unmodified llama.cpp with the weights in ordinary memory (`--load-mode none`), and the pager without a budget. Then perf profiles of each on 3B. On machine 4.

## What we found

Runs varied by 2 to 4 times for every system, so we compare best runs. The pager cost about 11% on 3B and nothing measurable on 8B. The slow runs spent 35 to 41% of their time in OpenMP threads spinning, waiting for a thread that had lost its CPU. The final grid later found the pager with 4 threads within the noise of unmodified llama.cpp.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `*.out`, `*.err`, `*.done` | One set of files per run: the generated text, llama.cpp's log and the one-line result |
| `perf_3b_*.txt`, `stat_3b_*.txt` | The perf profiles and counters |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h` | The pager header this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh no_limit`. It took about 15 minutes on our machine. It needs the 8B model and perf. Your results go to `~/reproduced/no_limit/`, separate from ours, so you can compare your `summary.txt` with the one here.
