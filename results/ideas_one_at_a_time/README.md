# What each idea added

**In the report:** Figure 6 (section 3.4).

## What it answers

How much does each of the pager's ideas contribute?

## What it runs

The 3B model at the 50% limit, with five versions run side by side: unmodified llama.cpp, the first pager (256 KB reads through the page cache, 1 worker, no loading ahead), then 8 MB `O_DIRECT` reads, then 3 workers, then loading ahead with tripwires. The versions are the same code with features turned off by settings. 3 rounds in shuffled order, on machine 4.

## What we found

The times were 1,832, 2,394, 1,075, 1,112 and 697 ms per token. The first pager was slower than unmodified llama.cpp. Direct reads and loading ahead gave the two large gains, and the full pager was 2.63 times faster.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `*.out`, `*.err`, `*.done` | One set of files per run: the generated text, llama.cpp's log and the one-line result |
| `summary.txt` | The numbers quoted in the report |

## How to rerun it

From the root of the repository, run `bash reproduce.sh ideas_one_at_a_time`. It took about 25 minutes on our machine. It also redraws Figure 6 in `~/reproduced/charts/`. Your results go to `~/reproduced/ideas_one_at_a_time/`, separate from ours, so you can compare your `summary.txt` with the one here.
