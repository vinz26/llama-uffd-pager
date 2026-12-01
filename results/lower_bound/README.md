# How close the pager is to the fastest possible speed

**In the report:** Table 13 (section 3.7).

## What it answers

How close is the pager to the fastest time per token possible on this machine?

## What it runs

The bound is the larger of the compute time and the time to read the streamed layers from disk. This experiment measures both inputs. It measures the disk's read speed with fio, using 8 MB direct reads from 1 and 3 jobs. It measures compute time with no memory limit, using unmodified llama.cpp with 3 and 4 threads over 5 rounds. The bytes streamed per token come from the pager's runs in `kernel_hints/`. On machine 6.

## What we found

The disk read 25.0 GB/s with 3 jobs, so reading never limits the bound. The bound is the compute time, 87 ms per token on 3B and 202 ms on 8B. The pager ran at 338 and 760 ms, about 4 times the bound.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | The fio results and one set of files per compute run |
| `summarize.py` | Turns the runs, and the pager runs in `kernel_hints/`, into `summary.txt` |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h`, `llama-pager.cpp` | The exact pager source this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh lower_bound`. It took a few minutes on our machine. It needs the 8B model. Your results go to `~/reproduced/lower_bound/`, separate from ours, so you can compare your `summary.txt` with the one here.
