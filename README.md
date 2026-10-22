# Layer-aware user-space pager for llama.cpp (CSC 501)

Running LLMs larger than their memory limit. We use Linux `userfaultfd` to take over loading the model's weights from the SSD, so we can keep some layers in memory and stream the others, without changing llama.cpp's compute code.

Team: Vineetha Vishwas Bhujle, Smruthi Bangalore Thandava Murthy.

## Status
- Milestone 1 (done): `tests/pager_test.c`, a userfaultfd fault handler that serves a region from a file and passes its checks.
- Milestone 2 (done): llama.cpp runs the 3B model with its weights served by our pager (`pager/`). Output is identical to the unmodified run and there is no second copy of the weights.
- Next: eviction under a memory limit, GGUF layer map, pinning and streaming, baselines, experiments. See `PROJECT_NOTES.md`.

## Where things are
- `PROJECT_NOTES.md`: design, environment, results, next steps. Start here.
- `RUNLOG.md`: every command we ran and what it showed.
- `commands_history.txt`: the exact shell history from the VCL machine.
- `pager/`: `llama-pager.h` (the pager) and `apply_pager_patch.py` (hooks it into llama.cpp).
- `tests/`: `pager_test.c`, the standalone userfaultfd test.
- `results/`: saved outputs from the baseline runs and Milestone 2.

## Reproduce Milestone 2
Needs llama.cpp tag **b11744** and a 4-bit GGUF model (we used Llama-3.2-3B-Instruct-Q4_K_M). Neither is in this repo.

1. Clone llama.cpp and check out tag b11744 into `~/llama.cpp`.
2. Copy the header: `cp pager/llama-pager.h ~/llama.cpp/src/`
3. From `~/llama.cpp`, apply the patch: `python3 /path/to/pager/apply_pager_patch.py` (it should print `patched src/llama-mmap.cpp`).
4. Build: `cmake -B build` then `cmake --build build -j4`.
5. Run with the pager on:
```
LLAMA_PAGER=1 ./build/bin/llama-completion -m ~/models/Llama-3.2-3B-Instruct-Q4_K_M.gguf -no-cnv -c 512 -ngl 0 -t 4 --temp 0 --no-repack -n 64 -p "Hello"
```
It prints `[pager] on: ...` at the start and `[pager] faults served: ...` at the end. Without `LLAMA_PAGER=1`, llama.cpp runs unmodified.

`--no-repack` is required. With repacking on, llama.cpp copies all weights at load time and the pager has no effect.

## Test program
```
gcc -O2 -pthread -o pager_test tests/pager_test.c
./pager_test 64 256
```
Prints PASS when the pager serves faults correctly (64 MB file, 256 KB chunks).

## Notes
- Measurements so far come from an NCSU VCL virtual machine, so absolute disk speeds may be optimistic.
- Each VCL reservation is a fresh machine. Keep everything re-creatable from this repo.
