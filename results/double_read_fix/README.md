# Fix for reading the same data twice

**In the report:** Tables 8 and 15 (section 3.8).

## What it answers

How much faster did the pager get once it stopped reading some parts of the model file twice? Before the fix, compute sometimes needed part of the next layer before the pager had loaded it. That part was read once right away for compute, and then a second time by the load that was already planned.

## What it runs

One build with the fix. Setting `LLAMA_PAGER_DEDUP=0` brings back the old behaviour, so old and new run side by side. The pager runs at the 50% limit with 3 compute threads: on 3B with 1, 2 and 3 workers, on 8B with 1 and 3 workers, and on 8B with disk reads capped at 500 MB/s. Unmodified llama.cpp runs for comparison. 5 rounds, 70 runs, on machine 7.

## What we found

Without the fix, the 8B pager read 8.8 GB too much with 3 workers, 39.7 GB with 1 worker and 17.6 GB under the read cap. The fix made it 1.05, 1.28 and 1.14 times faster. With the fix the pager reads exactly what it installs, and it was 3.16 times faster than unmodified llama.cpp on 8B and 3.34 times faster on 3B. All 70 outputs matched.

## Files

| File | What it is |
|---|---|
| `run.sh` | The script that ran the experiment |
| `run.log` | Its output, with one line per run: the time per token, the data read from disk and whether the output matched |
| `runs/` | One set of files per run: `.out` is the generated text, `.err` is llama.cpp's log (with the pager's own lines), `.done` is the one-line result |
| `summarize.py` | Turns the runs into `summary.txt` |
| `summary.txt` | The numbers quoted in the report |

## How to rerun it

From the root of the repository, run `bash reproduce.sh double_read_fix`. It took about 1.6 hours on our machine. It needs the 8B model. Your results go to `~/reproduced/double_read_fix/`, separate from ours, so you can compare your `summary.txt` with the one here.
