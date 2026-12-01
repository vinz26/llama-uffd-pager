# Huge pages: does the size of memory pages matter?

**In the report:** Table 16 (section 3.10). This answers the professor's question about page layout.

## What it answers

Would placing the weights in 2 MB huge pages make reading them faster?

## What it runs

`run.sh` runs a microbenchmark, `tests/page_layout_bench.c`, which reads 2 GB of memory in order, the way llama.cpp reads weights. It compares five page layouts with 1 and 4 threads over 5 rounds. `p6b.sh` and `p6c.sh` then run llama.cpp with and without the pager's huge-page option (`LLAMA_PAGER_HUGE=1`), with no limit and at the 50% limit. On machine 4.

## What we found

Huge pages were 11% faster with one thread, but with 4 threads memory bandwidth was the limit and the layout hardly mattered. In llama.cpp at the 50% limit, huge pages made no difference on 3B and were 5% slower on 8B. The streamed layers cannot use them anyway, because they are evicted on every token.

## Files

| File | What it is |
|---|---|
| `run.sh` | Runs the microbenchmark |
| `bench.log` | The microbenchmark's output |
| `summarize.py` | Turns `bench.log` into `summary.txt`: the median of the five rounds' medians, as in Table 16 |
| `summary.txt` | The numbers in Table 16 |
| `p6b.sh`, `p6c.sh` | Run llama.cpp with and without huge pages. Their output is in `p6b.log`, `p6c.log` and the `p6b/` and `p6c/` folders. Summarize them with `scripts/summarize_log.py`. |
| `page_layout_bench.c` | A copy of the benchmark's source |

## How to rerun it

From the root of the repository, run `bash reproduce.sh huge_pages`. It builds and runs the microbenchmark, which took about 3 minutes on our machine. Run `p6b.sh` and `p6c.sh` by hand for the llama.cpp runs, which took about 50 minutes. Your results go to `~/reproduced/huge_pages/`, separate from ours, so you can compare your `summary.txt` with the one here.
