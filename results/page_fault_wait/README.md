# Time spent waiting in page faults

**In the report:** Table 11 (section 3.5).

## What it answers

How much of their time do llama.cpp's compute threads spend waiting in page faults, with and without the pager? A page fault is the moment a thread touches a part of the model that is not in memory yet, and has to wait for it to be loaded.

## What it runs

bpftrace times every page fault of the llama.cpp process, measured the same way for every system. At the 50% limit, both models, 2 rounds in shuffled order: unmodified llama.cpp (4 threads), the `MADV_SEQUENTIAL` hint (4), the full kernel hints (3), and the pager with 3 and 4 threads. On machine 6.

## What we found

Compute threads spent 84 to 85% of their time in page faults with unmodified llama.cpp, 76 to 77% with the sequential hint and 70% with the full hints. With the pager it was 26 to 34% with 3 threads and 13 to 21% with 4. The pager also takes about 1% as many faults.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | One set of files per run, plus `.bt`, the bpftrace output |
| `summarize.py` | Turns the runs into `summary.txt` |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h`, `llama-pager.cpp` | The exact pager source this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh page_fault_wait`. It took about 20 minutes on our machine. It needs the 8B model and bpftrace. Your results go to `~/reproduced/page_fault_wait/`, separate from ours, so you can compare your `summary.txt` with the one here.
