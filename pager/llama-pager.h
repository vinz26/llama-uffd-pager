// llama-pager.h - Milestone 2: serve llama.cpp's model region with userfaultfd.
//
// Turned on with the environment variable LLAMA_PAGER=1. With it unset, llama.cpp
// behaves exactly as before.
//   LLAMA_PAGER_CHUNK_KB  size of each read from the file (default 256)
//
// llama_pager_create() returns an empty anonymous region the size of the model
// file. A handler thread fills it on demand: for each page fault it reads the
// matching chunk of the file with pread() and installs it with UFFDIO_COPY.
// When the program exits it prints how many faults were served.

#pragma once

#include <cstddef>
#include <cstdint>

#if defined(__linux__)

#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>

#include <fcntl.h>
#include <linux/userfaultfd.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>

#ifndef UFFD_USER_MODE_ONLY
#define UFFD_USER_MODE_ONLY 1
#endif

namespace llama_pager {

struct state {
    int      file_fd   = -1;
    int      uffd      = -1;
    char *   region    = nullptr;
    size_t   file_size = 0;   // real size of the file
    size_t   region_sz = 0;   // file size rounded up to a whole page
    size_t   chunk     = 0;   // bytes per read
    std::atomic<unsigned long> faults{0};
    std::atomic<unsigned long> bytes{0};
};

static state * g = nullptr;
static const size_t PAGE = 4096;

static void report() {
    if (!g) return;
    fprintf(stderr, "[pager] faults served: %lu, MB installed: %lu\n",
            g->faults.load(), g->bytes.load() >> 20);
}

// Read one chunk from the file and install it in the region.
static void serve(char * buf, size_t off, uint64_t fault_addr) {
    size_t len = g->region_sz - off < g->chunk ? g->region_sz - off : g->chunk;
    memset(buf, 0, len);                                  // zero the tail of the last page
    size_t want = g->file_size > off ? g->file_size - off : 0;
    if (want > len) want = len;
    size_t got = 0;
    while (got < want) {
        ssize_t r = pread(g->file_fd, buf + got, want - got, off + got);
        if (r <= 0) { perror("[pager] pread"); _exit(1); }
        got += (size_t) r;
    }

    struct uffdio_copy c;
    memset(&c, 0, sizeof c);
    c.dst = (uint64_t) g->region + off;
    c.src = (uint64_t) buf;
    c.len = len;
    if (ioctl(g->uffd, UFFDIO_COPY, &c) == 0) { g->bytes += len; return; }
    if (errno != EEXIST && errno != ENOENT) { perror("[pager] UFFDIO_COPY"); _exit(1); }

    // Some pages were already there (another thread faulted on this chunk first).
    for (size_t p = 0; p < len; p += PAGE) {
        struct uffdio_copy pc;
        memset(&pc, 0, sizeof pc);
        pc.dst = (uint64_t) g->region + off + p;
        pc.src = (uint64_t) buf + p;
        pc.len = PAGE;
        if (ioctl(g->uffd, UFFDIO_COPY, &pc) == 0) g->bytes += PAGE;
        else if (errno != EEXIST && errno != ENOENT) { perror("[pager] UFFDIO_COPY page"); _exit(1); }
    }
    struct uffdio_range r;
    r.start = fault_addr & ~(PAGE - 1);
    r.len   = PAGE;
    ioctl(g->uffd, UFFDIO_WAKE, &r);
}

static void handler() {
    char * buf = (char *) aligned_alloc(PAGE, g->chunk);
    struct pollfd pfd;
    pfd.fd = g->uffd;
    pfd.events = POLLIN;
    pfd.revents = 0;
    for (;;) {
        if (poll(&pfd, 1, -1) <= 0) continue;
        struct uffd_msg msg;
        ssize_t n = read(g->uffd, &msg, sizeof msg);
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) continue;
        if (n != (ssize_t) sizeof msg) { perror("[pager] read uffd"); _exit(1); }
        if (msg.event != UFFD_EVENT_PAGEFAULT) continue;
        g->faults++;
        uint64_t addr = msg.arg.pagefault.address;
        size_t off = ((addr - (uint64_t) g->region) / g->chunk) * g->chunk;
        serve(buf, off, addr);
    }
}

} // namespace llama_pager

static inline bool llama_pager_enabled() {
    const char * e = getenv("LLAMA_PAGER");
    return e && e[0] && e[0] != '0';
}

// Returns the region, or MAP_FAILED on error.
static inline void * llama_pager_create(int file_fd, size_t file_size) {
    using namespace llama_pager;
    g = new state();
    g->file_fd   = dup(file_fd);
    g->file_size = file_size;
    g->region_sz = (file_size + PAGE - 1) & ~(PAGE - 1);

    size_t chunk_kb = 256;
    if (const char * e = getenv("LLAMA_PAGER_CHUNK_KB")) {
        size_t v = strtoul(e, nullptr, 10);
        if (v >= 4 && v % 4 == 0) chunk_kb = v;
    }
    g->chunk = chunk_kb << 10;

    // Empty region: addresses only. Read+write so UFFDIO_COPY can install pages.
    g->region = (char *) mmap(NULL, g->region_sz, PROT_READ | PROT_WRITE,
                              MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (g->region == MAP_FAILED) { perror("[pager] mmap"); return MAP_FAILED; }

    int uffd = (int) syscall(SYS_userfaultfd, O_CLOEXEC | O_NONBLOCK | UFFD_USER_MODE_ONLY);
    if (uffd < 0 && errno == EINVAL) {
        uffd = (int) syscall(SYS_userfaultfd, O_CLOEXEC | O_NONBLOCK);
    }
    if (uffd < 0) { perror("[pager] userfaultfd (try sudo)"); return MAP_FAILED; }
    g->uffd = uffd;

    struct uffdio_api api;
    memset(&api, 0, sizeof api);
    api.api = UFFD_API;
    if (ioctl(uffd, UFFDIO_API, &api) < 0) { perror("[pager] UFFDIO_API"); return MAP_FAILED; }

    struct uffdio_register reg;
    memset(&reg, 0, sizeof reg);
    reg.range.start = (uint64_t) g->region;
    reg.range.len   = g->region_sz;
    reg.mode        = UFFDIO_REGISTER_MODE_MISSING;
    if (ioctl(uffd, UFFDIO_REGISTER, &reg) < 0) { perror("[pager] UFFDIO_REGISTER"); return MAP_FAILED; }

    std::thread(handler).detach();
    atexit(report);
    fprintf(stderr, "[pager] on: region %zu MB, chunk %zu KB\n", g->region_sz >> 20, chunk_kb);
    return g->region;
}

#else // not Linux: the pager is never used

static inline bool llama_pager_enabled() { return false; }
static inline void * llama_pager_create(int, size_t) { return nullptr; }

#endif
