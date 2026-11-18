// Public interface for the optional userfaultfd model pager.
#pragma once

#include <cstddef>

// True when LLAMA_PAGER is enabled. Always false on non-Linux platforms.
bool llama_pager_enabled();

// Returns an anonymous model region filled on demand, or MAP_FAILED on Linux
// initialization failure. The caller retains ownership of file_fd; the pager
// duplicates it. Workers live until process exit; only one model region is
// supported. Call only when llama_pager_enabled() is true.
// On non-Linux platforms this returns nullptr.
void * llama_pager_create(int file_fd, std::size_t file_size);
