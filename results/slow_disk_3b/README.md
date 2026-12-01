# Slow disk, 3B model

**In the report:** Table 14 (section 3.8).

## What it answers

Does the pager still help on a slower disk? Our virtual disk is much faster than a real SSD.

## What it runs

The 3B model at the 50% limit, unmodified llama.cpp against the pager, with disk reads capped by the cgroup io controller at 2,000 MB/s and 500 MB/s, and with no cap. 3 rounds in shuffled order, on machine 4.

## What we found

The pager was 2.29 times faster with no cap, 2.27 times at 2,000 MB/s and 1.63 times at 500 MB/s. At 500 MB/s both systems read at the cap the whole time, so the speedup equals the ratio of the data they read (124 against 76 GB).

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `*.out`, `*.err`, `*.done` | One set of files per run: the generated text, llama.cpp's log and the one-line result |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h` | The pager header this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh slow_disk_3b`. It took about 35 minutes on our machine. Your results go to `~/reproduced/slow_disk_3b/`, separate from ours, so you can compare your `summary.txt` with the one here.
