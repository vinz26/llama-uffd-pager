// pager_test.c - minimal userfaultfd pager.
//
// Maps an empty anonymous region the same size as a file, registers it with
// userfaultfd, and serves every page fault by reading the matching bytes from
// the file and installing them with UFFDIO_COPY. Then it checks the data,
// evicts everything with MADV_DONTNEED, and checks that faults come back.
//
// Build: gcc -O2 -pthread -o pager_test pager_test.c
// Run:   ./pager_test [size_MB] [chunk_KB]      (try sudo if it fails)

#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/userfaultfd.h>
#include <poll.h>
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

#ifndef UFFD_USER_MODE_ONLY
#define UFFD_USER_MODE_ONLY 1
#endif

#define PAGE 4096UL
#define PATTERN(i) ((uint64_t)(i) * 0x9E3779B97F4A7C15ULL + 1)

static size_t file_size, chunk;
static int file_fd, uffd;
static char *region;
static volatile int stop_flag;
static volatile unsigned long faults, bytes_copied;

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

// Creates the test file: word i holds PATTERN(i), so any byte is checkable.
static void make_file(const char *path, size_t size) {
    int fd = open(path, O_CREAT | O_TRUNC | O_WRONLY, 0644);
    if (fd < 0) { perror("create file"); exit(1); }
    size_t bufsz = 1 << 20;
    uint64_t *buf = malloc(bufsz);
    for (size_t off = 0; off < size; off += bufsz) {
        for (size_t j = 0; j < bufsz / 8; j++) buf[j] = PATTERN(off / 8 + j);
        if (write(fd, buf, bufsz) != (ssize_t)bufsz) { perror("write"); exit(1); }
    }
    free(buf);
    close(fd);
}

// Fill one chunk of the region from the file.
static void fill_chunk(char *buf, size_t off, uint64_t fault_addr) {
    size_t len = file_size - off < chunk ? file_size - off : chunk;
    ssize_t got = pread(file_fd, buf, len, off);
    if (got != (ssize_t)len) { perror("pread"); exit(1); }

    struct uffdio_copy c = { .dst = (uint64_t)region + off,
                             .src = (uint64_t)buf, .len = len, .mode = 0 };
    if (ioctl(uffd, UFFDIO_COPY, &c) == 0) { bytes_copied += len; return; }
    if (errno != EEXIST) { perror("UFFDIO_COPY"); exit(1); }

    // Some pages in the chunk were already present: fill the rest page by page.
    for (size_t p = 0; p < len; p += PAGE) {
        struct uffdio_copy pc = { .dst = (uint64_t)region + off + p,
                                  .src = (uint64_t)buf + p, .len = PAGE, .mode = 0 };
        if (ioctl(uffd, UFFDIO_COPY, &pc) == 0) bytes_copied += PAGE;
        else if (errno != EEXIST) { perror("UFFDIO_COPY page"); exit(1); }
    }
    // The faulting thread may still be asleep, so wake it.
    struct uffdio_range r = { .start = fault_addr & ~(PAGE - 1), .len = PAGE };
    ioctl(uffd, UFFDIO_WAKE, &r);
}

static void *handler(void *arg) {
    (void)arg;
    char *buf = aligned_alloc(PAGE, chunk);
    struct pollfd pfd = { .fd = uffd, .events = POLLIN };
    while (!stop_flag) {
        if (poll(&pfd, 1, 100) <= 0) continue;
        struct uffd_msg msg;
        ssize_t n = read(uffd, &msg, sizeof msg);
        if (n < 0 && errno == EAGAIN) continue;
        if (n != (ssize_t)sizeof msg) { perror("read uffd"); exit(1); }
        if (msg.event != UFFD_EVENT_PAGEFAULT) continue;
        faults++;
        uint64_t addr = msg.arg.pagefault.address;
        size_t off = ((addr - (uint64_t)region) / chunk) * chunk;
        fill_chunk(buf, off, addr);
    }
    free(buf);
    return NULL;
}

static unsigned long check_page(size_t page_idx) {
    volatile uint64_t *w = (volatile uint64_t *)(region + page_idx * PAGE);
    size_t first_word = page_idx * PAGE / 8;
    unsigned long bad = 0;
    if (w[0] != PATTERN(first_word)) bad++;
    if (w[PAGE / 8 - 1] != PATTERN(first_word + PAGE / 8 - 1)) bad++;
    return bad;
}

int main(int argc, char **argv) {
    size_t size_mb = argc > 1 ? strtoul(argv[1], 0, 10) : 64;
    size_t chunk_kb = argc > 2 ? strtoul(argv[2], 0, 10) : 256;
    file_size = size_mb << 20;
    chunk = chunk_kb << 10;
    if (chunk % PAGE || file_size % chunk) {
        fprintf(stderr, "chunk must be a multiple of 4 KB and divide the file size\n");
        return 1;
    }

    const char *path = "/tmp/pager_test.bin";
    make_file(path, file_size);
    file_fd = open(path, O_RDONLY);
    if (file_fd < 0) { perror("open"); return 1; }

    // Empty region: addresses only, no real memory yet.
    region = mmap(NULL, file_size, PROT_READ | PROT_WRITE,
                  MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (region == MAP_FAILED) { perror("mmap"); return 1; }

    uffd = syscall(SYS_userfaultfd, O_CLOEXEC | O_NONBLOCK | UFFD_USER_MODE_ONLY);
    if (uffd < 0 && errno == EINVAL)
        uffd = syscall(SYS_userfaultfd, O_CLOEXEC | O_NONBLOCK);
    if (uffd < 0) { perror("userfaultfd (try sudo)"); return 1; }

    struct uffdio_api api = { .api = UFFD_API, .features = 0 };
    if (ioctl(uffd, UFFDIO_API, &api) < 0) { perror("UFFDIO_API"); return 1; }
    struct uffdio_register reg = {
        .range = { .start = (uint64_t)region, .len = file_size },
        .mode = UFFDIO_REGISTER_MODE_MISSING };
    if (ioctl(uffd, UFFDIO_REGISTER, &reg) < 0) { perror("UFFDIO_REGISTER"); return 1; }

    pthread_t th;
    pthread_create(&th, NULL, handler, NULL);

    size_t npages = file_size / PAGE;
    unsigned long bad = 0;

    // Test 1: sequential pass. Expect one fault per chunk.
    double t0 = now();
    for (size_t p = 0; p < npages; p++) bad += check_page(p);
    double t1 = now();
    printf("sequential pass: %lu faults (expected %zu), %.0f MB/s, %lu bad pages\n",
           faults, file_size / chunk, size_mb / (t1 - t0), bad);

    // Test 2: evict everything, then touch pages in random order.
    madvise(region, file_size, MADV_DONTNEED);
    unsigned long faults_before = faults;
    srand(1);
    for (int i = 0; i < 2000; i++) bad += check_page(rand() % npages);
    printf("after eviction: %lu new faults on 2000 random reads, %lu bad pages total\n",
           faults - faults_before, bad);

    stop_flag = 1;
    pthread_join(th, NULL);
    printf("total faults: %lu, MB installed: %lu\n", faults, bytes_copied >> 20);
    printf(bad == 0 ? "PASS\n" : "FAIL: wrong data returned\n");
    return bad != 0;
}
