# Profile of the first pager

**In the report:** Sections 2.6 and 3.4.

## What it answers

Why was the first pager slower than unmodified llama.cpp?

## What it runs

The first pager had one thread that served every fault with 256 KB reads through the page cache. perf profiles it and unmodified llama.cpp on the 3B model under a 1,105 MB memory limit, 16 tokens each. The files at the top of the folder are timing runs of that pager with 1 to 3 threads and two read sizes. On machine 2.

## What we found

More than half of the pager thread's time went to page-cache work: adding pages to the cache, charging them to the cgroup, reclaiming them and copying them out. This is why the pager now reads with `O_DIRECT`, which skips the page cache.

## Files

| File | What it is |
|---|---|
| `profile/prof.sh` | The script that ran the profile |
| `profile/summary.txt` | The profile's results |
| `profile/*.txt` | The raw perf reports and run logs |
| `out_*.txt`, `err_*.txt`, `results.txt` | The timing runs |
| `llama-pager.h` | The pager header of that time |

## How to rerun it

Run `profile/prof.sh` by hand. It needs perf.
