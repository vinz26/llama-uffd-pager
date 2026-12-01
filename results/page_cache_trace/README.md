# What Linux keeps in memory without the pager

**In the report:** Sections 1.1 and 3.5.

## What it answers

Does Linux really evict the layer that llama.cpp needs next? This is the claim behind the whole project.

## What it runs

bpftrace watches two kernel tracepoints for the model file: a page read into the page cache, and a page evicted from it. It counts pages per 50 ms and per 2 MB of the file while unmodified llama.cpp generates 16 tokens. Runs at the 50% and 75% limits, and with the `MADV_SEQUENTIAL` and `MADV_RANDOM` hints, on both models, on machine 6. `summarize.py` maps file offsets to layers using `layer_map_3b/` and `layer_map_8b/`.

## What we found

At the 50% limit every layer was evicted between two uses, in exactly the order it had been read (rank correlation 1.000). The model was read 17 to 18 times in 18 passes. At 75% the same happened, only later. With `MADV_SEQUENTIAL`, Linux kept a fixed half of the file and read the model 10 times instead.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | One set of files per run, plus `.bt` (the trace), `_summary.txt` (the analysis) and `.png` (a plot of reads and evictions over time) |
| `summarize.py` | Analyses each trace and plots it |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h`, `llama-pager.cpp` | The exact pager source this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh page_cache_trace`. It took a few minutes on our machine. It needs the 8B model, bpftrace and matplotlib. Your results go to `~/reproduced/page_cache_trace/`, separate from ours, so you can compare your `summary.txt` with the one here.
