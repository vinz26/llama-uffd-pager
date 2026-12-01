# First grid: our first comparison at every memory limit

**In the report:** Table 8 (section 3.2). Its outputs are also the reference text that the other experiments compare against.

## What it answers

Our first measurement of every memory limit: how do unmodified llama.cpp, swap and the pager compare?

## What it runs

Both models, at memory limits of 25%, 50%, 75% and 100% of the model, and with no limit. Three systems, all with 4 compute threads: unmodified llama.cpp, swap and an earlier version of the pager. 3 runs per setting (6 at 100% and with no limit), 108 runs, on machine 3. It was run by `scripts/run_grid.sh`.

## What we found

The pager was 2.48 times faster than unmodified llama.cpp on 3B and 2.68 times faster on 8B at the 50% limit. All 108 outputs matched. The final grid (`final_grid/`) repeats this with the final code, more systems and better thread counts, so the report's main numbers come from there.

## Files

| File | What it is |
|---|---|
| `3b/`, `8b/` | One folder per model and memory limit, with the files of each run: `.out` (the generated text), `.err` (llama.cpp's log) and `.meta` (the run's settings and results) |
| `3b/nolimit/normal_r1.out`, `8b/nolimit/normal_r1.out` | The reference text that every other experiment compares its output with |
| `grid.csv` | All runs in one table, written by `scripts/collect.py` |
| `summary.txt` | Means and speedups per setting, from `scripts/collect.py` |
| `llama-pager.h` | The pager header this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh first_grid`. It took about several hours on our machine. It needs the 8B model. Your results go to `~/reproduced/first_grid/`, separate from ours, so you can compare your `summary.txt` with the one here.
