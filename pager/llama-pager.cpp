// llama-pager.cpp - fills llama.cpp's model memory on demand, using userfaultfd.
//
// Turn it on with the environment variable LLAMA_PAGER=1. If it is not set,
// llama.cpp works exactly as before.
//   LLAMA_PAGER_CHUNK_KB   size of each read from the file (default 8192)
//   LLAMA_PAGER_MAP=1      print the full layer map at start-up
//   LLAMA_PAGER_BUDGET_MB  memory the weights may use (default: no limit)
//   LLAMA_PAGER_BUFFER     number of streamed layers kept in memory (default 2)
//   LLAMA_PAGER_DIRECT=0   read through the page cache, not with O_DIRECT
//   LLAMA_PAGER_WORKERS    number of handler threads (default 3)
//   LLAMA_PAGER_AHEAD=0    with a budget, do not load the next streamed layer early
//   LLAMA_PAGER_HUGE=1     turn memory that is never dropped into 2 MB huge pages
//                          (experiment P6; off by default)
//   LLAMA_PAGER_PIN        where pinned layers go: spread (default), front or back
//                          (experiment E18)
//   LLAMA_PAGER_DEDUP=0    a fault does not remove the queued ranges it reads, so
//                          they get read twice (the old behaviour, experiment E20)
//
// llama_pager_create() returns an empty memory region the same size as the model
// file. Handler threads fill it when needed: for each page fault, one thread reads
// the matching chunk of the file with pread() and puts it in memory with
// UFFDIO_COPY. With several threads, different chunks load at the same time.
// Reads use O_DIRECT, which skips the kernel's page cache.
// At start-up the pager also reads the GGUF header to find where each layer is in
// the file (the layer map).
// With a budget, the map is used to split the memory:
//   - the tensors that are not in a layer are always kept,
//   - some layers, spread through the model, are pinned (always kept),
//   - the other layers are streamed.
// When a streamed layer starts, the workers drop the layer before it with
// MADV_DONTNEED and load the next streamed layer early, while compute works on
// the current one. The first whole page of each piece of an early-loaded layer
// is left out (a tripwire). When compute reaches that layer it faults on this
// page, and that tells the pager the layer has started. If a fault reads a range
// that is still waiting in the queue, the range is removed from the queue, so it
// is not read twice. If a range finishes loading after its layer was dropped, it
// is dropped too.
// With LLAMA_PAGER_HUGE=1 the region starts on a 2 MB boundary. UFFDIO_COPY
// always installs 4 KB pages, so a background thread turns each 2 MB block into
// one huge page with MADV_COLLAPSE, once the block is fully loaded and will never
// be dropped. Without a budget, that is every block. With a budget, it is the
// blocks that hold only pinned layers and non-layer tensors.
// When the program exits, it prints how many faults it served.
//
// This file also holds the hints baseline that the pager is compared against
// (experiment, D-73). With LLAMA_HINTS=<mode> instead of LLAMA_PAGER, llama.cpp
// keeps its own file mapping and the kernel does the paging, but it is given hints
// that follow the pager's plan. See "Hints baseline" below.


#include "llama-pager.h"
#include <cstdint>

#if defined(__linux__)

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <deque>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <utility>

#include "ggml.h"
#include "gguf.h"

#include <fcntl.h>
#include <linux/userfaultfd.h>
#include <poll.h>
#include <sys/eventfd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>

#ifndef UFFD_USER_MODE_ONLY
#define UFFD_USER_MODE_ONLY 1
#endif
#ifndef MADV_COLLAPSE
#define MADV_COLLAPSE 25
#endif

namespace llama_pager {

// Internal data and statistics
// ---------------------------------------------------------------------------

// One unbroken run of a layer's bytes in the file: [start, end). These are file
// offsets. They are also offsets into the region, because the region has the same
// layout as the file.
struct piece {
    size_t start;
    size_t end;
};

// A layer's bytes. Usually this is one piece. But tensors of other layers can sit
// in the middle of a layer and split it (layer 20 of Llama 3.2 3B).
struct layer_info {
    std::vector<piece> pieces;   // in file order
    size_t bytes     = 0;        // sum of its tensor sizes
    int    n_tensors = 0;
};

// A tensor that belongs to no layer (token_embd, output_norm, rope_freqs, ...).
struct other_tensor {
    std::string name;
    size_t      start;
    size_t      size;
};

// One layer piece (layer = N) or one other tensor (layer = -1). Used to find out
// what a fault address belongs to.
struct span {
    size_t start;
    size_t end;
    int    layer;
};

// A range for the workers to load: [start, end) of layer `layer`.
struct job {
    size_t start;
    size_t end;
    int    layer;
};

struct state {
    int      file_fd   = -1;
    int      direct_fd = -1;  // the same file opened with O_DIRECT, or -1
    std::atomic<bool> use_direct{false};   // turned off for good after an O_DIRECT error
    int      uffd      = -1;
    char *   region    = nullptr;
    size_t   file_size = 0;   // real size of the file
    size_t   region_sz = 0;   // file size rounded up to whole pages
    size_t   chunk     = 0;   // bytes per read
    size_t   n_workers = 3;   // handler threads (best in experiment A2)
    int      wake_fd   = -1;  // eventfd: readable while there are jobs to load early
    std::atomic<unsigned long> faults{0};
    std::atomic<unsigned long> bytes{0};
    std::atomic<unsigned long> evictions{0};
    std::atomic<unsigned long> joined{0};      // faults on a page that is already loaded or is being loaded
    std::atomic<unsigned long> ahead_bytes{0}; // bytes loaded early
    std::atomic<unsigned long> tripwires{0};   // faults on a tripwire page
    std::atomic<unsigned long> skipped{0};     // queued ranges that a fault read first (O-12, D-78)
    std::atomic<unsigned long> late_drops{0};  // ranges that finished loading after their layer was dropped (D-79)
    bool          huge = false;                // LLAMA_PAGER_HUGE=1
    unsigned long huge_blocks = 0;             // 2 MB blocks that could become huge pages
    std::atomic<unsigned long> huge_done{0};   // ... that did become huge pages
    std::atomic<unsigned long> huge_errors{0}; // failed MADV_COLLAPSE calls

    // Set before the workers start. Only read after that.
    std::vector<layer_info>   layers;   // layers[N] = tensors named blk.N.*
    std::vector<other_tensor> others;   // everything else, in file order
    std::vector<span>         spans;    // all pieces and other tensors, in file order
    bool              budget_on = false;  // off: every page stays once it is loaded
    bool              ahead     = true;   // load the next streamed layer early (with a budget)
    bool              dedup     = true;   // a fault removes the queued ranges it reads from the queue
    size_t            buffer_n  = 2;      // number of streamed layers in memory at once
    int               pin_place = 0;      // LLAMA_PAGER_PIN: 0 spread, 1 front, 2 back
    std::vector<char> pinned;             // pinned[N]: layer N is never dropped

    // Shared by the workers. Use only while holding mu.
    std::mutex                                 mu;
    std::vector<std::pair<size_t, size_t>>     in_flight;   // ranges being loaded right now
    std::vector<int>  loaded;             // streamed layers in memory (or queued), oldest first
    int               current = -1;      // streamed layer that compute is in (only when loading early)
    std::deque<job>   jobs;               // ranges to load early
};

static state * g = nullptr;
static const size_t PAGE = 4096;
static inline size_t page_down(size_t x) { return x & ~(PAGE - 1); }
static inline size_t page_up(size_t x)   { return (x + PAGE - 1) & ~(PAGE - 1); }

static void report() {
    if (!g) return;
    fprintf(stderr, "[pager] faults served: %lu, MB installed: %lu, layers evicted: %lu, "
            "joined a load in progress: %lu, MB loaded ahead: %lu, tripwire faults: %lu\n",
            g->faults.load(), g->bytes.load() >> 20, g->evictions.load(), g->joined.load(),
            g->ahead_bytes.load() >> 20, g->tripwires.load());
    if (g->budget_on) {
        fprintf(stderr, "[pager] queued ranges a fault read first: %lu, ranges dropped after a late load: %lu\n",
                g->skipped.load(), g->late_drops.load());
    }
    if (g->huge) {
        fprintf(stderr, "[pager] huge pages: %lu of %lu blocks (%lu MB), failed MADV_COLLAPSE calls: %lu\n",
                g->huge_done.load(), g->huge_blocks, g->huge_done.load() * 2, g->huge_errors.load());
    }
}

// GGUF layer map and memory budget
// ---------------------------------------------------------------------------

// Read the GGUF header and group the tensors into the pieces of each layer.
// The file is opened again through /proc, so the reader has its own file
// position. gguf moves the position while reading, and a dup()'d fd would share
// the position with llama.cpp.
static bool build_layer_map() {
    char path[64];
    snprintf(path, sizeof path, "/proc/self/fd/%d", g->file_fd);
    FILE * f = fopen(path, "rb");
    if (!f) { perror("[pager] layer map: open"); return false; }
    struct gguf_init_params params;
    params.no_alloc = true;      // read the header only, not the tensor data
    params.ctx      = nullptr;
    struct gguf_context * ctx = gguf_init_from_file_ptr(f, params);
    fclose(f);
    if (!ctx) { fprintf(stderr, "[pager] layer map: could not read the GGUF header\n"); return false; }

    // Position and layer of every tensor (-1 = not in a layer). Sort by position,
    // because the tensor list in the header may not be in file order.
    struct tensor_pos { size_t start, size; int layer; int64_t id; };
    std::vector<tensor_pos> ts;
    const size_t data = gguf_get_data_offset(ctx);   // tensor offsets start from here
    for (int64_t i = 0; i < gguf_get_n_tensors(ctx); i++) {
        int n = -1;
        if (sscanf(gguf_get_tensor_name(ctx, i), "blk.%d.", &n) != 1 || n < 0 || n >= 4096) n = -1;
        ts.push_back({data + gguf_get_tensor_offset(ctx, i), gguf_get_tensor_size(ctx, i), n, i});
    }
    std::stable_sort(ts.begin(), ts.end(),
                     [](const tensor_pos & a, const tensor_pos & b) { return a.start < b.start; });

    // Go through the file in order. If the tensor just before is from the same
    // layer, this tensor joins that layer's last piece. If not, it starts a new
    // piece. So a piece never holds bytes of another layer.
    int prev = -1;   // layer of the previous tensor
    for (const tensor_pos & t : ts) {
        if (t.layer < 0) {
            g->others.push_back({gguf_get_tensor_name(ctx, t.id), t.start, t.size});
            g->spans.push_back({t.start, t.start + t.size, -1});
        } else {
            if ((size_t) t.layer >= g->layers.size()) g->layers.resize(t.layer + 1);
            layer_info & l = g->layers[t.layer];
            if (t.layer == prev) {
                l.pieces.back().end = g->spans.back().end = t.start + t.size;
            } else {
                l.pieces.push_back({t.start, t.start + t.size});
                g->spans.push_back({t.start, t.start + t.size, t.layer});
            }
            l.bytes += t.size;
            l.n_tensors++;
        }
        prev = t.layer;
    }
    gguf_free(ctx);
    return true;
}

// Print one summary line. With LLAMA_PAGER_MAP=1, also print one line for each
// layer and each other tensor ("[pager] map ..."), in the same format that
// tests/check_layer_map.py uses.
static void print_layer_map() {
    const std::vector<layer_info> & L = g->layers;
    size_t min_b = SIZE_MAX, max_b = 0, other_b = 0, n_pieces = 0;
    int missing = 0, split = 0;
    for (const layer_info & l : L) {
        if (l.n_tensors == 0) { missing++; continue; }
        min_b = std::min(min_b, l.bytes);
        max_b = std::max(max_b, l.bytes);
        n_pieces += l.pieces.size();
        if (l.pieces.size() > 1) split++;
    }
    for (const other_tensor & t : g->others) other_b += t.size;
    if (min_b == SIZE_MAX) min_b = 0;   // there are no layers

    // Compare each span with the next one in the file.
    const std::vector<span> & S = g->spans;
    bool in_order = true;
    int shared = 0, last = -1;
    for (size_t k = 0; k < S.size(); k++) {
        if (S[k].layer >= 0) {
            if (S[k].layer < last) in_order = false;
            last = S[k].layer;
        }
        // One page holds the end of this span and the start of the next one.
        if (k + 1 < S.size() && S[k + 1].layer != S[k].layer &&
            (S[k].end - 1) / PAGE == S[k + 1].start / PAGE) shared++;
    }

    fprintf(stderr, "[pager] layer map: %zu layers (%.1f-%.1f MB each)%s, %s, %d split (%zu pieces), "
            "%d pages shared between neighbours; %zu other tensors, %.1f MB\n",
            L.size(), min_b / 1048576.0, max_b / 1048576.0,
            missing ? " SOME MISSING" : "",
            in_order ? "in file order" : "NOT in file order",
            split, n_pieces, shared, g->others.size(), other_b / 1048576.0);

    const char * e = getenv("LLAMA_PAGER_MAP");
    if (!e || !e[0] || e[0] == '0') return;
    for (size_t i = 0; i < L.size(); i++) {
        // Build one string first, so the log thread of llama.cpp cannot print in the middle of the line.
        std::string line = "[pager] map blk." + std::to_string(i) + " " +
                           std::to_string(L[i].bytes) + " " + std::to_string(L[i].n_tensors);
        for (const piece & p : L[i].pieces) {
            line += " " + std::to_string(p.start) + "-" + std::to_string(p.end);
        }
        fprintf(stderr, "%s\n", line.c_str());
    }
    for (const other_tensor & t : g->others) {
        fprintf(stderr, "[pager] map other %s %zu %zu\n", t.name.c_str(), t.start, t.size);
    }
}

// LLAMA_PAGER_PIN: where the pinned layers go. spread (default, 0), front (1:
// the first layers) or back (2: the last layers). front and back exist only to
// test the spread placement (experiment E18, D-74).
static int pin_place_setting() {
    const char * e = getenv("LLAMA_PAGER_PIN");
    if (!e || !strcmp(e, "spread")) return 0;
    if (!strcmp(e, "front")) return 1;
    if (!strcmp(e, "back"))  return 2;
    fprintf(stderr, "[pager] unknown LLAMA_PAGER_PIN=%s (spread, front or back), using spread\n", e);
    return 0;
}

// Split the budget. First the other tensors (always kept), then a buffer for
// buffer_n streamed layers, then as many pinned layers as fit, spread evenly.
// Returns false if the budget is too small for the other tensors and the buffer.
static bool plan_budget(size_t budget) {
    const std::vector<layer_info> & L = g->layers;
    const size_t N = L.size();
    size_t other_b = 0, max_b = 0;
    for (const other_tensor & t : g->others) other_b += t.size;
    size_t layers_b = 0;
    for (const layer_info & l : L) { max_b = std::max(max_b, l.bytes); layers_b += l.bytes; }

    // Everything fits, so pin every layer. Nothing is streamed, so no buffer is needed.
    if (budget >= other_b + layers_b) {
        g->pinned.assign(N, 1);
        fprintf(stderr, "[pager] budget %zu MB: other tensors %.1f MB, no buffer, "
                "pinned %zu of %zu layers (%.1f MB): all\n",
                budget >> 20, other_b / 1048576.0, N, N, layers_b / 1048576.0);
        return true;
    }

    const size_t need = other_b + g->buffer_n * max_b;
    if (budget < need) {
        fprintf(stderr, "[pager] budget %zu MB is too small: the other tensors and the buffer "
                "need %zu MB\n", budget >> 20, (need >> 20) + 1);
        return false;
    }

    // Pin as many layers as fit. With P pinned layers, the i-th one is the middle
    // layer of the i-th of P equal parts: (2i + 1) * N / (2P). LLAMA_PAGER_PIN=front
    // or back pins the first or last P layers instead (experiment E18, D-74).
    auto pick = [&](size_t i, size_t P) -> size_t {
        if (g->pin_place == 1) return i;              // front
        if (g->pin_place == 2) return N - P + i;      // back
        return (2 * i + 1) * N / (2 * P);             // spread
    };
    // P comes from the spread placement. Front and back keep the same P (fewer only
    // if those layers do not fit), so E18 compares the placement, not the number of layers.
    auto fits = [&](size_t P, bool spread) {
        size_t b = 0;
        for (size_t i = 0; i < P; i++) b += L[spread ? (2 * i + 1) * N / (2 * P) : pick(i, P)].bytes;
        return b;
    };
    size_t P = N, pinned_b = 0;
    for (; P > 0 && fits(P, true) > budget - need; P--) {}
    for (; P > 0 && fits(P, false) > budget - need; P--) {}
    pinned_b = P ? fits(P, false) : 0;
    g->pinned.assign(N, 0);
    std::string list;
    for (size_t i = 0; i < P; i++) {
        const size_t n = pick(i, P);
        g->pinned[n] = 1;
        list += " " + std::to_string(n);
    }
    if (g->pin_place) fprintf(stderr, "[pager] pinned layers placed: %s\n", g->pin_place == 1 ? "front" : "back");
    fprintf(stderr, "[pager] budget %zu MB: other tensors %.1f MB, buffer %zu x %.1f MB, "
            "pinned %zu of %zu layers (%.1f MB):%s\n",
            budget >> 20, other_b / 1048576.0, g->buffer_n, max_b / 1048576.0,
            P, N, pinned_b / 1048576.0, list.c_str());
    return true;
}

// Fault handling, eviction, and loading ahead
// ---------------------------------------------------------------------------

// The last span that overlaps the page at offset off (a shared page overlaps
// two spans), or nullptr if there is none.
static const span * find_span(size_t off) {
    auto it = std::upper_bound(g->spans.begin(), g->spans.end(), off + PAGE - 1,
                               [](size_t o, const span & s) { return o < s.start; });
    if (it == g->spans.begin()) return nullptr;
    --it;
    return it->end > off ? &*it : nullptr;
}

// Drop the pages of layer n in [lo, hi). Each piece is rounded inward to whole
// pages, because a page that the piece covers only in part also holds bytes of
// a neighbour.
static void drop_pages(int n, size_t lo, size_t hi) {
    for (const piece & p : g->layers[n].pieces) {
        const size_t s = std::max(lo, page_up(p.start));
        const size_t e = std::min(hi, page_down(p.end));
        if (e > s && madvise(g->region + s, e - s, MADV_DONTNEED) != 0) perror("[pager] madvise");
    }
}

// Drop the pages of a streamed layer, and remove its ranges that are still
// waiting in the queue. Call this while holding mu.
static void evict(int n) {
    g->jobs.erase(std::remove_if(g->jobs.begin(), g->jobs.end(),
                                 [n](const job & j) { return j.layer == n; }), g->jobs.end());
    drop_pages(n, 0, SIZE_MAX);
    g->evictions++;
}

// A worker has just installed [start, end) of streamed layer n. Another worker
// may have evicted n while this range was being read. Then these pages arrived
// after the eviction and would stay until n is evicted again, so drop them now
// (D-79). n was kept when the range was taken, so if n is not kept now, it was
// evicted. Call this while holding mu, so no fault can start n again in between.
static void drop_if_evicted(int n, size_t start, size_t end) {
    if (std::find(g->loaded.begin(), g->loaded.end(), n) != g->loaded.end()) return;
    drop_pages(n, start, end);
    g->late_drops++;
}

// Read [off, off + len) from the file and put it in the region.
// fault_addr is the address that faulted, or 0 when loading early.
static void serve(char * buf, size_t off, size_t len, uint64_t fault_addr) {
    size_t want = g->file_size > off ? g->file_size - off : 0;   // bytes of file data in the range
    if (want > len) want = len;
    size_t got = 0;
    // O_DIRECT needs buf, offset and length to be page-aligned, and they are. So
    // ask for the whole range. The read is short only at the end of the file.
    // If a read stops off a page boundary, finish with normal reads.
    // After an error, O_DIRECT is turned off for all workers. The handle stays
    // open, because another worker may still be reading with it.
    while (g->use_direct && got < want && got % PAGE == 0) {
        ssize_t r = pread(g->direct_fd, buf + got, len - got, off + got);
        if (r < 0 && g->use_direct.exchange(false)) {
            perror("[pager] O_DIRECT read, using normal reads from now on");
        }
        if (r <= 0) break;
        got += (size_t) r;
    }
    while (got < want) {
        ssize_t r = pread(g->file_fd, buf + got, want - got, off + got);
        if (r <= 0) { perror("[pager] pread"); _exit(1); }
        got += (size_t) r;
    }
    memset(buf + got, 0, len - got);                      // fill the part after the end of the file with zeros

    struct uffdio_copy c;
    memset(&c, 0, sizeof c);
    c.dst = (uint64_t) g->region + off;
    c.src = (uint64_t) buf;
    c.len = len;
    if (ioctl(g->uffd, UFFDIO_COPY, &c) == 0) { g->bytes += len; return; }

    // Some pages were already there. Either another worker loaded a range that
    // overlaps this one, or eviction kept a page shared with a neighbour. Install
    // the rest around them, skipping one page at a time only where needed.
    // EEXIST (or ENOENT, a hole that llama.cpp unmapped): the first page cannot be
    // filled. EAGAIN: the first c.copy bytes went in, then a page was already there.
    size_t done = 0;
    for (;;) {
        if (errno != EEXIST && errno != ENOENT && errno != EAGAIN) { perror("[pager] UFFDIO_COPY"); _exit(1); }
        if (c.copy > 0) { g->bytes += c.copy; done += c.copy; }
        else            done += PAGE;
        if (done >= len) break;
        memset(&c, 0, sizeof c);
        c.dst = (uint64_t) g->region + off + done;
        c.src = (uint64_t) buf + done;
        c.len = len - done;
        if (ioctl(g->uffd, UFFDIO_COPY, &c) == 0) { g->bytes += len - done; break; }
    }
    if (!fault_addr) return;
    // The page that faulted may be one that was already there.
    struct uffdio_range r;
    r.start = page_down(fault_addr);
    r.len   = PAGE;
    ioctl(g->uffd, UFFDIO_WAKE, &r);
}

// The next streamed layer after layer l in compute order. After the last layer it
// goes back to layer 0 (the next token). Returns -1 if there is none.
static int next_streamed(int l) {
    const int n = (int) g->layers.size();
    for (int k = 1; k <= n; k++) {
        const int c = (l + k) % n;
        if (!g->pinned[c] && g->layers[c].n_tensors > 0) return c;
    }
    return -1;
}

// Layer l and the next buffer_n - 1 streamed layers after it. These are the
// layers to keep while compute is in layer l.
static std::vector<int> layers_to_keep(int l) {
    std::vector<int> keep = {l};
    for (int c = l; keep.size() < g->buffer_n; ) {
        c = next_streamed(c);
        if (c < 0 || std::find(keep.begin(), keep.end(), c) != keep.end()) break;
        keep.push_back(c);
    }
    return keep;
}

// The tripwire of a piece: its first whole page. Loading early leaves it out, so
// compute faults on it when it reaches the piece. (The page before it is shared
// with a neighbour, so it may already be loaded.)
static size_t tripwire(size_t piece_start) { return page_up(piece_start); }

// Queue layer n to be loaded early. The ranges use the same chunk grid as the
// reads for faults. The tripwire of each piece and the page before it are left
// out. Call this while holding mu.
static void queue_layer(int n) {
    for (const piece & p : g->layers[n].pieces) {
        size_t s = tripwire(p.start) + PAGE;
        const size_t e = page_up(p.end);
        while (s < e) {
            const size_t next = std::min(e, (s / g->chunk + 1) * g->chunk);
            g->jobs.push_back({s, next, n});
            s = next;
        }
    }
    const uint64_t one = 1;
    if (write(g->wake_fd, &one, sizeof one) < 0) perror("[pager] eventfd write");
}

// Compute has reached streamed layer l (when loading early). Keep l and the next
// buffer_n - 1 streamed layers, drop the others, and queue the new ones.
// Call this while holding mu.
static void layer_started(int l) {
    g->current = l;
    const std::vector<int> keep = layers_to_keep(l);
    for (int x : g->loaded) {
        if (std::find(keep.begin(), keep.end(), x) == keep.end()) evict(x);
    }
    for (size_t k = 1; k < keep.size(); k++) {
        if (std::find(g->loaded.begin(), g->loaded.end(), keep[k]) == g->loaded.end()) queue_layer(keep[k]);
    }
    g->loaded = keep;
}

// Handle one page fault at addr.
static void handle_fault(char * buf, uint64_t addr) {
    g->faults++;
    const size_t page = page_down(addr - (uint64_t) g->region);
    // The page is already there. Another worker installed it after this fault was
    // queued, and its UFFDIO_COPY woke the thread. Check this first, so that an old
    // fault is not mistaken for its layer starting again.
    unsigned char present = 0;
    if (mincore(g->region + page, PAGE, &present) == 0 && (present & 1)) { g->joined++; return; }
    size_t off = page / g->chunk * g->chunk;
    size_t end = std::min(off + g->chunk, g->region_sz);
    int streamed_layer = -1;   // the streamed layer that [off, end) belongs to, if any
    {
        // The bookkeeping is shared, so only one worker can use it at a time.
        // Reading and copying happen outside the lock, so several ranges load at once.
        std::lock_guard<std::mutex> lock(g->mu);
        if (g->budget_on) {
            if (const span * s = find_span(page)) {
                const int l = s->layer;
                const bool streamed = l >= 0 && !g->pinned[l];
                if (streamed) streamed_layer = l;
                if (streamed && g->ahead) {
                    // A fault in a streamed layer that is not the current one
                    // (normally on its tripwire) means compute has reached it.
                    if (l != g->current) layer_started(l);
                } else if (streamed && std::find(g->loaded.begin(), g->loaded.end(), l) == g->loaded.end()) {
                    // Without loading early: a streamed layer that is not loaded has
                    // just started. Make room by dropping the oldest streamed layer.
                    if (g->loaded.size() >= g->buffer_n) {
                        evict(g->loaded.front());
                        g->loaded.erase(g->loaded.begin());
                    }
                    g->loaded.push_back(l);
                }
                // Read only the pages of this span, so bytes of a neighbour are not
                // loaded without being counted.
                off = std::max(off, page_down(s->start));
                end = std::min(end, page_up(s->end));
                // A tripwire: the rest of the piece is loaded early, or already queued.
                if (streamed && g->ahead && page == tripwire(s->start)) {
                    off = page;
                    end = page + PAGE;
                    g->tripwires++;
                }
            }
        }
        // Another worker is loading this page. Its UFFDIO_COPY will wake this thread too.
        for (const auto & r : g->in_flight) {
            if (r.first <= page && page < r.second) { g->joined++; return; }
        }
        // Queued ranges inside [off, end) would be read again later (O-12). This
        // read already covers them, so remove them from the queue (D-78). Inside a
        // piece, both use the same chunk grid, so a queued range is either inside
        // [off, end) or completely outside it.
        if (g->dedup && !g->jobs.empty()) {
            const size_t before = g->jobs.size();
            g->jobs.erase(std::remove_if(g->jobs.begin(), g->jobs.end(),
                                         [off, end](const job & j) { return off <= j.start && j.end <= end; }),
                          g->jobs.end());
            g->skipped += before - g->jobs.size();
        }
        g->in_flight.push_back({off, end});
    }
    serve(buf, off, end - off, addr);
    std::lock_guard<std::mutex> lock(g->mu);
    g->in_flight.erase(std::find(g->in_flight.begin(), g->in_flight.end(), std::make_pair(off, end)));
    if (streamed_layer >= 0) drop_if_evicted(streamed_layer, off, end);
}

// Take the next range to load early. Returns false if there is none.
static bool take_job(job & j) {
    std::lock_guard<std::mutex> lock(g->mu);
    if (g->jobs.empty()) {
        uint64_t v;   // nothing to do: make wake_fd not readable until more work is queued
        if (read(g->wake_fd, &v, sizeof v) < 0 && errno != EAGAIN) perror("[pager] eventfd read");
        return false;
    }
    j = g->jobs.front();
    g->jobs.pop_front();
    g->in_flight.push_back({j.start, j.end});
    return true;
}

static void handler() {
    char * buf = (char *) aligned_alloc(PAGE, g->chunk);
    struct pollfd pfd[2];
    pfd[0].fd = g->uffd;    pfd[0].events = POLLIN; pfd[0].revents = 0;
    pfd[1].fd = g->wake_fd; pfd[1].events = POLLIN; pfd[1].revents = 0;
    for (;;) {
        // Handle page faults first, because a compute thread waits for each one.
        struct uffd_msg msg;
        ssize_t n = read(g->uffd, &msg, sizeof msg);
        if (n == (ssize_t) sizeof msg) {
            if (msg.event == UFFD_EVENT_PAGEFAULT) handle_fault(buf, msg.arg.pagefault.address);
            continue;
        }
        if (n >= 0 || (errno != EAGAIN && errno != EINTR)) { perror("[pager] read uffd"); _exit(1); }
        // Then load early.
        job j;
        if (take_job(j)) {
            serve(buf, j.start, j.end - j.start, 0);
            g->ahead_bytes += j.end - j.start;
            std::lock_guard<std::mutex> lock(g->mu);
            g->in_flight.erase(std::find(g->in_flight.begin(), g->in_flight.end(),
                                         std::make_pair(j.start, j.end)));
            drop_if_evicted(j.layer, j.start, j.end);
            continue;
        }
        poll(pfd, 2, -1);
    }
}

// Optional huge-page promotion
// ---------------------------------------------------------------------------

static const size_t HUGE_SZ = 2UL << 20;

// LLAMA_PAGER_HUGE=1: turn blocks that are never dropped into huge pages, once
// all their pages are loaded. In a userfaultfd region, MADV_COLLAPSE needs every
// page of the block to be present (it does not fill holes behind the back of the
// handler). It can also fail when there is no free 2 MB of memory, so each block
// is tried a few times.
static void collapser() {
    // A block qualifies if no piece of a streamed layer touches it. Keep one page
    // of margin for pages that are shared with a neighbour.
    std::vector<size_t> todo;
    for (size_t b = 0; b + HUGE_SZ <= g->region_sz; b += HUGE_SZ) {
        bool ok = true;
        if (g->budget_on) {
            for (const span & s : g->spans) {
                if (s.layer >= 0 && !g->pinned[s.layer] && s.start < b + HUGE_SZ + PAGE && b < s.end + PAGE) { ok = false; break; }
            }
        }
        if (ok) todo.push_back(b);
    }
    g->huge_blocks = todo.size();
    std::vector<int> tries(todo.size(), 0);
    std::vector<unsigned char> present(HUGE_SZ / PAGE);
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    // Check every 0.5 s, for up to 10 minutes. Stop when every block is done or
    // given up. Also stop when nothing has changed for 60 s after some blocks were
    // done. (A block that is never read, such as the file header, never becomes
    // complete.)
    int idle = 0;
    for (int round = 0; round < 1200; round++) {
        size_t left = 0;
        const unsigned long before = g->huge_done.load();
        for (size_t i = 0; i < todo.size(); i++) {
            if (tries[i] < 0 || tries[i] >= 5) continue;
            left++;
            char * p = g->region + todo[i];
            if (mincore(p, HUGE_SZ, present.data()) != 0) continue;
            bool all = true;
            for (unsigned char c : present) if (!(c & 1)) { all = false; break; }
            if (!all) continue;
            if (madvise(p, HUGE_SZ, MADV_COLLAPSE) == 0) { g->huge_done++; tries[i] = -1; }
            else {
                if (g->huge_errors++ == 0) perror("[pager] MADV_COLLAPSE (first failure)");
                tries[i]++;
            }
        }
        if (g->huge_done.load() != before) {
            clock_gettime(CLOCK_MONOTONIC, &t1);
            fprintf(stderr, "[pager] huge pages: %lu blocks done %.1f s after start-up\n", g->huge_done.load(),
                    (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9);
        }
        if (left == 0) break;
        idle = g->huge_done.load() == before ? idle + 1 : 0;
        if (idle >= 120 && g->huge_done.load() > 0) break;
        usleep(500000);
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);
    fprintf(stderr, "[pager] huge pages: collapsing finished %.1f s after start-up\n",
            (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9);
}

// Hints baseline (experiment, D-73)
// ---------------------------------------------------------------------------
// LLAMA_HINTS=<mode> keeps the normal file mapping of llama.cpp, so the kernel
// pages the model as usual. It adds hints that follow the pager's plan:
//   random      madvise(MADV_RANDOM) on the whole mapping: no read-ahead
//   sequential  madvise(MADV_SEQUENTIAL) on the whole mapping
//   pin         mlock the non-layer tensors and the layers the budget pins
//               (the same plan_budget() as the pager). The kernel pages the rest.
//   stream      pin, and when compute reaches a streamed layer, keep the same
//               window as the pager (LLAMA_PAGER_BUFFER streamed layers). Ask the
//               kernel to read the next streamed layer (MADV_WILLNEED), and drop
//               the streamed layers outside the window (MADV_DONTNEED on the
//               mapping, then POSIX_FADV_DONTNEED on the page cache)
//   cb          only the layer callback, with no hints: this measures its cost
// pin and stream need LLAMA_PAGER_BUDGET_MB, and a memlock limit above the pinned
// size. Layer starts come from llama_hints_eval_cb(), which makes the scheduler
// stop at the first node of each layer. A helper thread gives the hints, so
// compute does not wait for them (the pager's workers do the same for its reads).

enum hints_mode { H_RANDOM, H_SEQUENTIAL, H_PIN, H_STREAM, H_CB };

struct hints_state {
    hints_mode mode = H_CB;
    char *     addr = nullptr;    // the mapping of the file made by llama.cpp
    int        fd   = -1;         // our own handle to the file
    size_t     size = 0;          // file size
    bool       layer_events = false;   // the callback asks to see layer starts
    std::mutex              mu;
    std::condition_variable cv;
    std::deque<int>         started;   // layer starts not handled yet (use only while holding mu)
    // Used only by the helper thread.
    std::vector<int> loaded;           // streamed layers in the window, oldest first
    int              current = -1;     // streamed layer that compute is in
    std::atomic<unsigned long> events{0};    // layer starts seen by the callback
    std::atomic<unsigned long> willneed{0};  // bytes asked for early
    std::atomic<unsigned long> dropped{0};   // bytes dropped
    std::atomic<unsigned long> locked{0};    // bytes locked
    std::atomic<unsigned long> errors{0};    // failed hint calls
};

static hints_state * h = nullptr;

static const char * hints_name(hints_mode m) {
    switch (m) {
        case H_RANDOM:     return "random";
        case H_SEQUENTIAL: return "sequential";
        case H_PIN:        return "pin";
        case H_STREAM:     return "stream";
        default:           return "cb";
    }
}

static void hints_report() {
    if (!h) return;
    fprintf(stderr, "[hints] layer starts: %lu, MB asked for ahead: %lu, MB dropped: %lu, "
            "MB locked: %lu, failed calls: %lu\n",
            h->events.load(), h->willneed.load() >> 20, h->dropped.load() >> 20,
            h->locked.load() >> 20, h->errors.load());
}

static void hint_failed(const char * what, int err) {
    if (h->errors++ == 0) fprintf(stderr, "[hints] %s failed (first failure): %s\n", what, strerror(err));
}

// Round [start, end) to whole pages, inside the mapping. Round outward for lock
// and read-ahead. Round inward for drop, because a page that is only partly
// covered also holds bytes of a neighbour.
static bool page_range(size_t start, size_t end, bool outward, size_t & s, size_t & e) {
    if (outward) { s = page_down(start); e = page_up(end); }
    else         { s = page_up(start); e = page_down(end); }
    e = std::min(e, page_up(h->size));
    return e > s;
}

static void hint_lock(size_t start, size_t end) {
    size_t s, e;
    if (!page_range(start, end, true, s, e)) return;
    if (mlock(h->addr + s, e - s) == 0) h->locked += e - s;
    else                                hint_failed("mlock", errno);
}

static void hint_willneed(int n) {
    for (const piece & p : g->layers[n].pieces) {
        size_t s, e;
        if (!page_range(p.start, p.end, true, s, e)) continue;
        if (madvise(h->addr + s, e - s, MADV_WILLNEED) == 0) h->willneed += e - s;
        else                                                 hint_failed("MADV_WILLNEED", errno);
    }
}

static void hint_drop(int n) {
    for (const piece & p : g->layers[n].pieces) {
        size_t s, e;
        if (!page_range(p.start, p.end, false, s, e)) continue;
        // Unmap first, because the page cache drops only pages that nobody maps.
        if (madvise(h->addr + s, e - s, MADV_DONTNEED) != 0) hint_failed("MADV_DONTNEED", errno);
        const int r = posix_fadvise(h->fd, (off_t) s, (off_t) (e - s), POSIX_FADV_DONTNEED);
        if (r != 0) hint_failed("POSIX_FADV_DONTNEED", r);
        h->dropped += e - s;
    }
}

// Compute has reached layer l. Keep the same window as layer_started() of the
// pager does. Pinned layers and repeated starts change nothing.
static void hint_layer_started(int l) {
    if (l < 0 || (size_t) l >= g->layers.size() || g->pinned[l] || l == h->current) return;
    h->current = l;
    const std::vector<int> keep = layers_to_keep(l);
    for (int x : h->loaded) {
        if (std::find(keep.begin(), keep.end(), x) == keep.end()) hint_drop(x);
    }
    for (size_t k = 1; k < keep.size(); k++) {
        if (std::find(h->loaded.begin(), h->loaded.end(), keep[k]) == h->loaded.end()) hint_willneed(keep[k]);
    }
    h->loaded = keep;
}

// Helper thread: handles the latest layer start. If it is behind, the older
// starts are skipped. The window for the latest start drops what they kept.
static void hinter() {
    for (;;) {
        int l;
        {
            std::unique_lock<std::mutex> lock(h->mu);
            h->cv.wait(lock, [] { return !h->started.empty(); });
            l = h->started.back();
            h->started.clear();
        }
        if (h->mode == H_STREAM) hint_layer_started(l);
    }
}

} // namespace llama_pager

// Public API and initialization
// ---------------------------------------------------------------------------

bool llama_pager_enabled() {
    const char * e = getenv("LLAMA_PAGER");
    return e && e[0] && e[0] != '0';
}

// Returns the region, or MAP_FAILED on error.
void * llama_pager_create(int file_fd, size_t file_size) {
    using namespace llama_pager;
    g = new state();
    g->file_fd   = dup(file_fd);
    g->file_size = file_size;
    g->region_sz = page_up(file_size);

    size_t chunk_kb = 8192;   // fastest under a limit with O_DIRECT (experiment A1)
    if (const char * e = getenv("LLAMA_PAGER_CHUNK_KB")) {
        size_t v = strtoul(e, nullptr, 10);
        if (v >= 4 && v % 4 == 0) chunk_kb = v;
    }
    g->chunk = chunk_kb << 10;

    size_t budget_mb = 0;
    if (const char * e = getenv("LLAMA_PAGER_BUDGET_MB")) budget_mb = strtoul(e, nullptr, 10);
    if (const char * e = getenv("LLAMA_PAGER_BUFFER")) {
        size_t v = strtoul(e, nullptr, 10);
        if (v >= 1) g->buffer_n = v;
    }
    if (const char * e = getenv("LLAMA_PAGER_WORKERS")) {
        size_t v = strtoul(e, nullptr, 10);
        if (v >= 1 && v <= 64) g->n_workers = v;
    }
    if (const char * e = getenv("LLAMA_PAGER_AHEAD")) g->ahead = e[0] != '0';
    if (const char * e = getenv("LLAMA_PAGER_HUGE")) g->huge = e[0] && e[0] != '0';
    if (const char * e = getenv("LLAMA_PAGER_DEDUP")) g->dedup = e[0] != '0';
    g->pin_place = pin_place_setting();

    // Wakes idle workers when ranges are queued to load early.
    g->wake_fd = eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK);
    if (g->wake_fd < 0) { perror("[pager] eventfd"); return MAP_FAILED; }

    // A second handle with O_DIRECT, opened through /proc like the layer map.
    // If the filesystem refuses it, all reads go through the page cache.
    const char * de = getenv("LLAMA_PAGER_DIRECT");
    if (!de || de[0] != '0') {
        char path[64];
        snprintf(path, sizeof path, "/proc/self/fd/%d", g->file_fd);
        g->direct_fd = open(path, O_RDONLY | O_DIRECT | O_CLOEXEC);
        if (g->direct_fd < 0) perror("[pager] O_DIRECT open, using normal reads");
        else                  g->use_direct = true;
    }

    // An empty region: only addresses, no data. It is read+write so UFFDIO_COPY can
    // install pages. With huge pages, map 2 MB more and start on a 2 MB boundary,
    // so file offset 2 MB * k is the start of a huge page (the extra is never used).
    const size_t extra = g->huge ? HUGE_SZ : 0;
    char * m = (char *) mmap(NULL, g->region_sz + extra, PROT_READ | PROT_WRITE,
                             MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (m == MAP_FAILED) { perror("[pager] mmap"); return MAP_FAILED; }
    // Do not mark it MADV_HUGEPAGE. MADV_COLLAPSE does not need it, and without it
    // khugepaged leaves the region alone (it could merge a streamed layer).
    g->region = g->huge ? (char *) (((uintptr_t) m + HUGE_SZ - 1) & ~(HUGE_SZ - 1)) : m;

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

    fprintf(stderr, "[pager] on: region %zu MB, chunk %zu KB, %s reads, %zu worker%s\n",
            g->region_sz >> 20, chunk_kb, g->use_direct ? "O_DIRECT" : "normal",
            g->n_workers, g->n_workers == 1 ? "" : "s");

    // Without a budget, the map is only printed, so the pager still works if the
    // map cannot be built. A budget cannot be split without the map.
    const bool have_map = build_layer_map();
    if (have_map) print_layer_map();
    if (budget_mb) {
        if (!have_map || !plan_budget(budget_mb << 20)) { errno = EINVAL; return MAP_FAILED; }
        g->budget_on = true;
        fprintf(stderr, "[pager] loading ahead: %s\n", g->ahead ? "on, with tripwires" : "off");
        if (!g->dedup) fprintf(stderr, "[pager] LLAMA_PAGER_DEDUP=0: queued ranges a fault reads are read again\n");
    }

    // Start the threads last, so they see the finished map and plan. Each thread
    // has its own read buffer of one chunk.
    for (size_t i = 0; i < g->n_workers; i++) std::thread(handler).detach();
    if (g->huge) {
        fprintf(stderr, "[pager] huge pages: on\n");
        std::thread(collapser).detach();
    }
    atexit(report);
    return g->region;
}

bool llama_hints_enabled() {
    const char * e = getenv("LLAMA_HINTS");
    return e && e[0] && e[0] != '0';
}

void llama_hints_attach(void * addr, int file_fd, size_t file_size) {
    using namespace llama_pager;
    const std::string m = getenv("LLAMA_HINTS");
    hints_mode mode;
    if      (m == "random")     mode = H_RANDOM;
    else if (m == "sequential") mode = H_SEQUENTIAL;
    else if (m == "pin")        mode = H_PIN;
    else if (m == "stream")     mode = H_STREAM;
    else if (m == "cb")         mode = H_CB;
    else {
        fprintf(stderr, "[hints] unknown LLAMA_HINTS=%s (random, sequential, pin, stream or cb)\n", m.c_str());
        exit(1);
    }
    h = new hints_state();
    h->mode = mode;
    h->addr = (char *) addr;
    h->size = file_size;
    h->fd   = dup(file_fd);   // llama.cpp may close its own handle after loading
    fprintf(stderr, "[hints] on: %s\n", hints_name(mode));

    if (mode == H_RANDOM || mode == H_SEQUENTIAL) {
        if (madvise(h->addr, page_up(file_size),
                    mode == H_RANDOM ? MADV_RANDOM : MADV_SEQUENTIAL) != 0) {
            hint_failed(mode == H_RANDOM ? "MADV_RANDOM" : "MADV_SEQUENTIAL", errno);
        }
    }

    if (mode == H_PIN || mode == H_STREAM) {
        // Use the layer map and the plan of the pager, with the same budget.
        g = new state();
        g->file_fd   = h->fd;
        g->file_size = file_size;
        g->region_sz = page_up(file_size);
        if (const char * e = getenv("LLAMA_PAGER_BUFFER")) {
            size_t v = strtoul(e, nullptr, 10);
            if (v >= 1) g->buffer_n = v;
        }
        g->pin_place = pin_place_setting();
        size_t budget_mb = 0;
        if (const char * e = getenv("LLAMA_PAGER_BUDGET_MB")) budget_mb = strtoul(e, nullptr, 10);
        if (!budget_mb) {
            fprintf(stderr, "[hints] %s needs LLAMA_PAGER_BUDGET_MB\n", hints_name(mode));
            exit(1);
        }
        if (!build_layer_map()) exit(1);
        print_layer_map();
        if (!plan_budget(budget_mb << 20)) exit(1);
        // Lock what the pager always keeps: the non-layer tensors and the pinned layers.
        for (const other_tensor & t : g->others) hint_lock(t.start, t.start + t.size);
        for (size_t n = 0; n < g->layers.size(); n++) {
            if (!g->pinned[n]) continue;
            for (const piece & p : g->layers[n].pieces) hint_lock(p.start, p.end);
        }
        fprintf(stderr, "[hints] locked %.1f MB (non-layer tensors and pinned layers)%s\n",
                h->locked.load() / 1048576.0, h->errors.load() ? ", SOME LOCKS FAILED" : "");
    }

    if (mode == H_STREAM || mode == H_CB) {
        h->layer_events = true;
        std::thread(hinter).detach();
    }
    atexit(hints_report);
}

bool llama_hints_eval_cb(struct ggml_tensor * t, bool ask, void *) {
    using namespace llama_pager;
    // The first node of each layer is named "attn_norm-<layer>". We do not want to
    // see any other node (ask), and we need nothing after it is computed.
    int il = -1, end = 0;
    if (!h || !h->layer_events || sscanf(t->name, "attn_norm-%d%n", &il, &end) != 1 || t->name[end] != '\0') {
        return !ask;
    }
    if (ask) return true;
    h->events++;
    {
        std::lock_guard<std::mutex> lock(h->mu);
        h->started.push_back(il);
    }
    h->cv.notify_one();
    return true;
}

#else // not Linux: the pager and the hints are not used

bool llama_pager_enabled() { return false; }
void * llama_pager_create(int, size_t) { return nullptr; }
bool llama_hints_enabled() { return false; }
void llama_hints_attach(void *, int, size_t) {}
bool llama_hints_eval_cb(struct ggml_tensor *, bool ask, void *) { return !ask; }

#endif
