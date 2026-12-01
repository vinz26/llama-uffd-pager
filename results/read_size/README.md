# Read size

**In the report:** Section 3.4.

## What it answers

How large should each of the pager's reads be?

## What it runs

The 3B model under a 1,105 MB memory limit. An early version of the pager, without loading ahead, reads with `O_DIRECT` in pieces of 4, 8 and 16 MB. Unmodified llama.cpp runs for comparison. 3 rounds, on machine 2.

## What we found

8 MB was the fastest (834, 733 and 747 ms per token for 4, 8 and 16 MB), so 8 MB became the default.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run |
| `out_*.txt`, `err_*.txt` | The generated text and llama.cpp's log of each run |
| `summary.txt` | The results, with our notes |
| `llama-pager.h` | The pager header this experiment ran with |

## How to rerun it

From the root of the repository, run `bash reproduce.sh read_size`. It takes under an hour. Your results go to `~/reproduced/read_size/`, separate from ours, so you can compare your `summary.txt` with the one here.
