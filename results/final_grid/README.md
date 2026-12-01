# Final grid: the main comparison

**In the report:** Figure 5 and Tables 4, 6, 9 and 10 (section 3.3). This is the main result.

## What it answers

How fast is each way of running llama.cpp at each memory limit, measured with the final code on one machine?

## What it runs

Both models, at memory limits of 25%, 50%, 75% and 100% of the model, and with no limit. Six systems: unmodified llama.cpp (4 compute threads), swap (4), the `MADV_SEQUENTIAL` kernel hint (4), the full kernel hints (3), and the pager with 3 and with 4 compute threads. Each run generates 64 tokens from the prompt "Hello" after the page cache is cleared. There are 5 rounds (3 for swap) in shuffled order, 264 runs in all, on machine 7. The systems are described in [results/README.md](../README.md#systems-compared).

## What we found

Below 100%, the pager is the fastest system at every limit on both models. At the 50% limit it is 3.19 times faster than unmodified llama.cpp on 8B and 3.27 times faster on 3B. It is 1.52 to 1.60 times faster than the full kernel hints at every limit below 100%. Unmodified llama.cpp barely gets faster with more memory, and swap is the slowest system everywhere. Every output matched unmodified llama.cpp.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | One set of files per run: `.out` is the generated text, `.err` is llama.cpp's log (with the pager's own lines), `.done` is the one-line result |
| `summarize.py` | Turns the runs into `summary.txt` and `summary.csv` |
| `summary.txt` | The numbers quoted in the report |
| `summary.csv` | The same numbers as a table, which `scripts/make_charts.py` draws as Figure 5 |

## How to rerun it

From the root of the repository, run `bash reproduce.sh final_grid`. It took about 4.2 hours on our machine. It needs the 8B model, and 4 GB of free swap for the swap runs on 8B. Your results go to `~/reproduced/final_grid/`, separate from ours, so you can compare your `summary.txt` with the one here.
