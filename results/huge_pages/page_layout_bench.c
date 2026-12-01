// Does the physical page layout of the weights change how fast the CPU can sweep them?
// (The professor's question: map the weights to pages in a way that suits the CPU's
// hardware prefetcher. D-04, P6.)
//
// Fills a region of SIZE_MB in one of several ways, then sweeps it in order the way a
// matrix-vector product reads weights, with 1 and with 4 threads, and reports GB/s.
//   4k_seq      4 KB pages, filled in address order (frames usually close to in order)
//   4k_scatter  4 KB pages, filled in random page order (virtual neighbours land on
//               unrelated physical frames)
//   2m_thp      transparent huge pages (MADV_HUGEPAGE): 2 MB physically contiguous
//   uffd        registered with userfaultfd and filled with UFFDIO_COPY in 8 MB pieces,
//               as the pager does (4 KB pages)
//   uffd_coll   as uffd, then MADV_HUGEPAGE + MADV_COLLAPSE: can a userfaultfd region
//               be turned into huge pages after it is filled?
//
// Build: gcc -O3 -march=native -pthread -o page_layout_bench tests/page_layout_bench.c
// Run:   ./page_layout_bench [size_MB] [repeats]
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/userfaultfd.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#ifndef MADV_COLLAPSE
#define MADV_COLLAPSE 25
#endif
#ifndef UFFD_USER_MODE_ONLY
#define UFFD_USER_MODE_ONLY 1
#endif

#define HUGE (2UL << 20)
#define PAGE 4096UL

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

// AnonHugePages of this process, in MB, from smaps_rollup.
static long anon_huge_mb(void) {
    FILE * f = fopen("/proc/self/smaps_rollup", "r");
    char line[256];
    long kb = -1;
    while (f && fgets(line, sizeof line, f)) {
        if (sscanf(line, "AnonHugePages: %ld kB", &kb) == 1) break;
    }
    if (f) fclose(f);
    return kb < 0 ? -1 : kb / 1024;
}

static void * map_aligned(size_t size) {
    // over-allocate so the region starts on a 2 MB boundary
    char * p = mmap(NULL, size + HUGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) { perror("mmap"); exit(1); }
    char * a = (char *) (((uintptr_t) p + HUGE - 1) & ~(HUGE - 1));
    return a;
}

static void fill_page(char * dst, size_t idx) {
    uint64_t * q = (uint64_t *) dst;
    uint64_t x = idx * 0x9E3779B97F4A7C15ULL + 1;
    for (size_t i = 0; i < PAGE / 8; i++) { x ^= x << 13; x ^= x >> 7; x ^= x << 17; q[i] = x; }
}

static char * make_region(const char * mode, size_t size) {
    char * a = map_aligned(size);
    size_t pages = size / PAGE;
    if (!strcmp(mode, "4k_seq")) {
        madvise(a, size, MADV_NOHUGEPAGE);
        for (size_t i = 0; i < pages; i++) fill_page(a + i * PAGE, i);
    } else if (!strcmp(mode, "4k_scatter")) {
        madvise(a, size, MADV_NOHUGEPAGE);
        size_t * order = malloc(pages * sizeof *order);
        for (size_t i = 0; i < pages; i++) order[i] = i;
        srand(42);
        for (size_t i = pages - 1; i > 0; i--) {
            size_t j = ((size_t) rand() * RAND_MAX + rand()) % (i + 1);
            size_t t = order[i]; order[i] = order[j]; order[j] = t;
        }
        for (size_t i = 0; i < pages; i++) fill_page(a + order[i] * PAGE, order[i]);
        free(order);
    } else if (!strcmp(mode, "2m_thp")) {
        if (madvise(a, size, MADV_HUGEPAGE)) perror("MADV_HUGEPAGE");
        for (size_t i = 0; i < pages; i++) fill_page(a + i * PAGE, i);
    } else if (!strncmp(mode, "uffd", 4)) {
        int uffd = syscall(SYS_userfaultfd, O_CLOEXEC | UFFD_USER_MODE_ONLY);
        if (uffd < 0) { perror("userfaultfd"); exit(1); }
        struct uffdio_api api = { .api = UFFD_API };
        if (ioctl(uffd, UFFDIO_API, &api)) { perror("UFFDIO_API"); exit(1); }
        if (!strcmp(mode, "uffd_coll") && madvise(a, size, MADV_HUGEPAGE)) perror("MADV_HUGEPAGE");
        struct uffdio_register reg = { .range = { (uintptr_t) a, size }, .mode = UFFDIO_REGISTER_MODE_MISSING };
        if (ioctl(uffd, UFFDIO_REGISTER, &reg)) { perror("UFFDIO_REGISTER"); exit(1); }
        const size_t piece = 8UL << 20;
        char * src = aligned_alloc(PAGE, piece);
        for (size_t off = 0; off < size; off += piece) {
            size_t len = size - off < piece ? size - off : piece;
            for (size_t i = 0; i < len / PAGE; i++) fill_page(src + i * PAGE, (off / PAGE) + i);
            struct uffdio_copy c = { .dst = (uintptr_t) a + off, .src = (uintptr_t) src, .len = len };
            if (ioctl(uffd, UFFDIO_COPY, &c) || c.copy != (int64_t) len) { perror("UFFDIO_COPY"); exit(1); }
        }
        free(src);
        if (!strcmp(mode, "uffd_coll")) {
            double t0 = now();
            int r = madvise(a, size, MADV_COLLAPSE);
            printf("  MADV_COLLAPSE: %s (%.2f s)\n", r ? strerror(errno) : "ok", now() - t0);
        }
        // the uffd stays open (and registered) for the sweep, as in the pager
    } else {
        fprintf(stderr, "unknown mode %s\n", mode); exit(1);
    }
    return a;
}

struct job { const uint64_t * p; size_t n; uint64_t sum; };

static void * sweep(void * arg) {
    struct job * j = arg;
    uint64_t s0 = 0, s1 = 0, s2 = 0, s3 = 0;
    for (size_t i = 0; i < j->n; i += 4) { s0 += j->p[i]; s1 += j->p[i + 1]; s2 += j->p[i + 2]; s3 += j->p[i + 3]; }
    j->sum = s0 + s1 + s2 + s3;
    return NULL;
}

// One pass over the region with nt threads, each reading its own contiguous part.
static double pass(const char * a, size_t size, int nt) {
    pthread_t th[16];
    struct job jobs[16];
    size_t part = size / nt / 8;
    double t0 = now();
    for (int t = 0; t < nt; t++) {
        jobs[t] = (struct job) { (const uint64_t *) a + t * part, part, 0 };
        pthread_create(&th[t], NULL, sweep, &jobs[t]);
    }
    uint64_t s = 0;
    for (int t = 0; t < nt; t++) { pthread_join(th[t], NULL); s += jobs[t].sum; }
    double dt = now() - t0;
    if (s == 42) printf("!");  // keep the sum alive
    return size / dt / 1e9;
}

static int cmp(const void * x, const void * y) {
    double a = *(const double *) x, b = *(const double *) y;
    return (a > b) - (a < b);
}

int main(int argc, char ** argv) {
    size_t size = (argc > 1 ? atol(argv[1]) : 2048) << 20;
    int reps = argc > 2 ? atoi(argv[2]) : 10;
    const char * modes[] = { "4k_seq", "4k_scatter", "2m_thp", "uffd", "uffd_coll" };
    const char * only = getenv("MODE");
    printf("size %zu MB, %d repeats; GB/s: best / median\n", size >> 20, reps);
    for (int m = 0; m < 5; m++) {
        if (only && strcmp(only, modes[m])) continue;
        long h0 = anon_huge_mb();
        double t0 = now();
        char * a = make_region(modes[m], size);
        double fill = now() - t0;
        long huge = anon_huge_mb() - h0;
        printf("%-11s fill %.2f s, huge pages %ld MB\n", modes[m], fill, huge);
        for (int nt = 1; nt <= 4; nt += 3) {
            double r[64];
            pass(a, size, nt);  // warm-up
            for (int i = 0; i < reps; i++) r[i] = pass(a, size, nt);
            qsort(r, reps, sizeof *r, cmp);
            printf("  %d thread%s: %6.2f / %6.2f\n", nt, nt > 1 ? "s" : " ", r[reps - 1], r[reps / 2]);
        }
        fflush(stdout);
        munmap(a, size);  // leaves the alignment slack mapped; fine for a benchmark
    }
    return 0;
}
