# Worker count

**In the report:** Section 3.4.

## What it answers

How many worker threads does loading ahead need?

## What it runs

The 3B model under a 1,105 MB memory limit. Loading ahead off with 3 workers, and on with 1, 2, 3 and 4 workers. Unmodified llama.cpp runs for comparison. 3 rounds, on machine 2, followed by a perf profile of loading ahead with 3 workers.

## What we found

Loading ahead with 1, 2, 3 and 4 workers gave 770, 497, 423 and 428 ms per token, so 3 workers became the default. Loading ahead needs more than one worker, so that one can serve faults while the others load.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run |
| `out_*.txt`, `err_*.txt` | The generated text and llama.cpp's log of each run |
| `on_w3.*.txt` | The perf profile |
| `summary.txt` | The results, with our notes |
| `llama-pager.h` | The pager header this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh worker_count`. It takes under an hour. Your results go to `~/reproduced/worker_count/`, separate from ours, so you can compare your `summary.txt` with the one here.
