# Thread counts

**In the report:** Section 3.1.

## What it answers

Which number of compute threads is fastest for unmodified llama.cpp and for the pager?

## What it runs

At the 50% limit, unmodified llama.cpp and the pager each with 3 and 4 compute threads, side by side: 5 rounds on 8B and 3 rounds on 3B, in shuffled order, on machine 5.

## What we found

Unmodified llama.cpp was fastest with 4 threads (3,841 against 4,766 ms per token on 8B). The pager was fastest with 3 (1,219 against 1,433 ms), because its worker threads need a free CPU. So every later experiment compares each system at its own best thread count.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | One set of files per run: `.out` is the generated text, `.err` is llama.cpp's log (with the pager's own lines), `.done` is the one-line result |
| `summary.txt` | The numbers quoted in the report |
| `llama-pager.h` | The pager header this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh thread_counts`. It took about 1 hour on our machine. It needs the 8B model. Your results go to `~/reproduced/thread_counts/`, separate from ours, so you can compare your `summary.txt` with the one here.
