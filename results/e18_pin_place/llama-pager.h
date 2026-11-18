// Public interface for the optional userfaultfd model pager, and for the
// kernel-hints baseline it is compared against (experiment, D-73).
#pragma once

#include <cstddef>

struct ggml_tensor;

// True when LLAMA_PAGER is enabled. Always false on non-Linux platforms.
bool llama_pager_enabled();

// Returns an anonymous model region filled on demand, or MAP_FAILED on Linux
// initialization failure. The caller retains ownership of file_fd; the pager
// duplicates it. Workers live until process exit; only one model region is
// supported. Call only when llama_pager_enabled() is true.
// On non-Linux platforms this returns nullptr.
void * llama_pager_create(int file_fd, std::size_t file_size);

// Hints baseline: llama.cpp keeps its normal file mapping, and the kernel keeps
// paging it, but is given madvise/posix_fadvise/mlock hints that follow the
// pager's plan. LLAMA_HINTS=random|sequential|pin|stream|cb chooses the hints
// (see llama-pager.cpp). Always false on non-Linux platforms.
bool llama_hints_enabled();

// Called once with llama.cpp's mapping of the model file, after llama.cpp's own
// hints. The caller retains ownership of file_fd. Exits the process if the
// chosen hints need a budget (LLAMA_PAGER_BUDGET_MB) that is missing or too small.
void llama_hints_attach(void * addr, int file_fd, std::size_t file_size);

// ggml scheduler evaluation callback (ggml_backend_sched_eval_callback). It asks
// to see each layer's first node ("attn_norm-<layer>"), which tells the hints
// baseline that compute has reached that layer. user_data is unused.
bool llama_hints_eval_cb(struct ggml_tensor * t, bool ask, void * user_data);
