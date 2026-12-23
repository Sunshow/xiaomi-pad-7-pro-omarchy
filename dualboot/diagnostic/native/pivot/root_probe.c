/* SPDX-License-Identifier: MIT
 * VM-only PID 1. Both roots contain m3.bin. A second CPU observes opens
 * relative to /proc/1/root, following PID 1 across exec and root changes.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>

#define FW "lib/firmware/ath12k/WCN7850/hw2.0/m3.bin"
static int serial = 2;
static void fail(const char *why)
{
    dprintf(serial, "ROOTTEST error: %s (%d)\n", why, errno);
    if (getpid() == 1)
        for (;;) pause();
    _exit(1);
}
#define CHECK(c) do { if (!(c)) fail(#c); } while (0)
static void pin(int cpu)
{
    cpu_set_t mask;
    CPU_ZERO(&mask);
    CPU_SET(cpu, &mask);
    CHECK(sched_setaffinity(0, sizeof(mask), &mask) == 0);
}

static long long micros(void)
{
    struct timespec t;
    CHECK(clock_gettime(CLOCK_MONOTONIC, &t) == 0);
    return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}

static void observe(int proc, int ready, dev_t olddev, dev_t newdev)
{
    int old = 0, misses = 0;
    long long start = micros(), first = 0;
    pin(1);
    while (micros() - start < 5000000) {
        int fd = openat(proc, "1/root/" FW, O_RDONLY);
        if (fd < 0) {
            CHECK(errno == ENOENT);
            if (!misses++) first = micros();
            continue;
        }
        struct stat st;
        CHECK(fstat(fd, &st) == 0 && st.st_size == 299660);
        close(fd);
        if (st.st_dev == olddev) {
            if (!old++) CHECK(write(ready, "1", 1) == 1);
            continue;
        }
        CHECK(st.st_dev == newdev && old > 0);
        dprintf(serial, "ROOTTEST old=%d missed=%d new=1 first_miss_to_new_us=%lld\n",
                old, misses, first ? micros() - first : 0LL);
        _exit(0);
    }
    fail("timeout");
}

static void copy(const char *src, const char *dst, mode_t mode)
{
    char buf[16384];
    int in = open(src, O_RDONLY), out = open(dst, O_CREAT|O_WRONLY|O_EXCL, mode);
    ssize_t n;
    CHECK(in >= 0 && out >= 0);
    while ((n = read(in, buf, sizeof(buf))) > 0)
        CHECK(write(out, buf, n) == n);
    CHECK(!n);
    close(in);
    close(out);
}

int main(int argc, char **argv)
{
    if (getpid() != 1 || argc != 1) return 2;
    if (!strcmp(argv[0], "/sbin/init")) {
        int status;
        serial = 9;
        CHECK(access("/new-vm", F_OK) == 0);
        CHECK(wait(&status) > 0 && status == 0);
        CHECK(access("/" FW, R_OK) == 0 && access("/old-vm", F_OK) != 0);
        dprintf(serial, "ROOTTEST ready pid1\n");
        for (;;) pause();
    }
    if (access("/old-vm", R_OK)) return 3;
    CHECK(mount("devtmpfs", "/dev", "devtmpfs", 0, NULL) == 0);
    int console = open("/dev/ttyAMA0", O_WRONLY|O_NOCTTY);
    CHECK(console >= 0 && dup2(console, 9) == 9);
    serial = 9;
    int pivot = !access("/pivot-vm", F_OK);
    dprintf(serial, "ROOTTEST mode=%s\n", pivot ? "pivot" : "switch");
    pin(0);
    CHECK(mount("proc", "/proc", "proc", 0, NULL) == 0);
    int proc = open("/proc", O_DIRECTORY);
    CHECK(proc >= 0);
    CHECK(mount("tmpfs", "/mnt/newroot", "tmpfs", 0, NULL) == 0);
    CHECK(chdir("/mnt/newroot") == 0);
    const char *dirs[] = {"dev", "proc", "usr", "usr/lib", "usr/lib/firmware",
        "usr/lib/firmware/ath12k", "usr/lib/firmware/ath12k/WCN7850",
        "usr/lib/firmware/ath12k/WCN7850/hw2.0", "sbin"};
    for (unsigned i = 0; i < sizeof(dirs)/sizeof(*dirs); ++i)
        CHECK(mkdir(dirs[i], 0755) == 0);
    CHECK(symlink("usr/lib", "lib") == 0);
    copy("/" FW, FW, 0644);
    copy("/init", "sbin/init", 0755);
    copy("/old-vm", "new-vm", 0644);
    struct stat a, b;
    CHECK(stat("/" FW, &a) == 0 && stat(FW, &b) == 0 && a.st_dev != b.st_dev);
    CHECK(mount("/proc", "proc", NULL, MS_MOVE, NULL) == 0);
    CHECK(mount("/dev", "dev", NULL, MS_MOVE, NULL) == 0);
    int p[2];
    CHECK(pipe2(p, O_CLOEXEC) == 0);
    pid_t child = fork();
    CHECK(child >= 0);
    if (!child) {
        close(p[0]);
        observe(proc, p[1], a.st_dev, b.st_dev);
    }
    char c;
    close(proc);
    close(p[1]);
    CHECK(read(p[0], &c, 1) == 1);
    close(p[0]);
    if (pivot) {
        CHECK(chdir("/") == 0);
        execl("/bin/muyu-pivot", "/bin/muyu-pivot", (char *)NULL);
    } else {
        CHECK(chdir("/") == 0);
        execl("/bin/switch_root", "/bin/switch_root", "/mnt/newroot", "/sbin/init", (char *)NULL);
    }
    fail("exec");
}
