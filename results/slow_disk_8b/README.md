# Slow disk, 8B model

**In the report:** Table 14 (section 3.8).

## What it answers

The same question as `slow_disk_3b/`, on the larger model.

## What it runs

The 8B model at the 50% limit, unmodified llama.cpp against the pager, with disk reads capped at 1,000 MB/s and 500 MB/s, and with no cap. 3 rounds in shuffled order, on machine 4.

## What we found

The pager was 2.60 times faster with no cap, 1.62 times at 1,000 MB/s and 1.42 times at 500 MB/s. At 500 MB/s the speedup equals the ratio of the data read (203 against 141 GB).

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `*.out`, `*.err`, `*.done` | One set of files per run: the generated text, llama.cpp's log and the one-line result |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h` | The pager header this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh slow_disk_8b`. It took about 1.1 hours on our machine. It needs the 8B model. Your results go to `~/reproduced/slow_disk_8b/`, separate from ours, so you can compare your `summary.txt` with the one here.
