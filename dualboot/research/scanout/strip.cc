// SPDX-License-Identifier: MIT
// Virtual GKI lab only. The sole output device is a volatile portion of the
// emulated panel. Reject any alternative path, disk or SCSI controller.
#include <cerrno>
#include <sys/ioctl.h>
#include <sys/statfs.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <linux/fs.h>
#include <linux/magic.h>

#define DT34 "/sys/firmware/devicetree/base"
#define VIEW34 DT34 "/pmem@e4200000"
#define SPLASH34 DT34 "/reserved-memory/splash_region"
#define REGION34 "/sys/bus/nd/devices/region0"
#define NS34 REGION34 "/namespace0.0"
#define BLOCK34 "/sys/class/block/pmem0"

static bool exact34(const char *path, const void *want, size_t len) {
    char data[192];
    if (len >= sizeof(data)) return false;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return false;
    ssize_t n = read(fd, data, sizeof(data));
    char extra;
    bool ok = n == (ssize_t)len && !memcmp(data, want, len) && read(fd, &extra, 1) == 0;
    return !close(fd) && ok;
}

static bool link34(const char *path, const char *expected) {
    char target[192];
    ssize_t n = readlink(path, target, sizeof(target));
    return n == (ssize_t)strlen(expected) && !memcmp(target, expected, n);
}

static bool devices34(const char *path, bool blocks) {
    DIR *dir = opendir(path);
    if (!dir) return false;
    unsigned found = 0;
    errno = 0;
    while (auto *entry = readdir(dir)) {
        const char *n = entry->d_name;
        if (!strcmp(n, ".") || !strcmp(n, "..")) continue;
        if (blocks) {
            if (!strcmp(n, "pmem0")) { ++found; continue; }
            const char *s = !strncmp(n,"loop",4) ? n+4 : !strncmp(n,"ram",3) ? n+3 : nullptr;
            if (s && *s && !s[strspn(s,"0123456789")]) continue;
        }
        closedir(dir);
        return false;
    }
    bool ok = !errno && found == unsigned(blocks);
    return !closedir(dir) && ok;
}

#define EXACT34(p,s) exact34(p, s, sizeof(s)-1)
static int stripe34(bool eligible) {
    struct utsname version;
    struct statfs mem;
    if (getpid()!=1 || uname(&version) || strcmp(version.release,"6.1.75-android14-11-ge82e02537794-mi") ||
        statfs("/dev",&mem) || (mem.f_type != TMPFS_MAGIC && mem.f_type != RAMFS_MAGIC)) return 1;
    if (!eligible) return 2;
    if (mount("sysfs","/sys","sysfs",MS_RDONLY|MS_NOEXEC|MS_NODEV|MS_NOSUID,nullptr)) return 3;
    if (!EXACT34(DT34 "/model","linux,dummy-virt\0") ||
        !EXACT34(DT34 "/compatible","linux,dummy-virt\0")) return 4;
    if (!EXACT34(SPLASH34 "/no-map","") ||
        !EXACT34(SPLASH34 "/reg","\0\0\0\0\xe3\x94\0\0\0\0\0\0\x02\xb0\0\0") ||
        !EXACT34(VIEW34 "/compatible","pmem-region\0") ||
        !EXACT34(VIEW34 "/volatile","") ||
        !EXACT34(VIEW34 "/reg","\0\0\0\0\xe4\x20\0\0\0\0\0\0\0\x80\0\0")) return 5;
    if (!devices34("/sys/class/scsi_host",false) || !devices34("/sys/block",true) ||
        !EXACT34("/proc/modules","")) return 6;
    if (!EXACT34(REGION34 "/devtype","nd_volatile\n") || !EXACT34(NS34 "/mode","raw\n") ||
        !EXACT34(REGION34 "/resource","0xe4200000\n") || !EXACT34(NS34 "/resource","0xe4200000\n") ||
        !EXACT34(REGION34 "/size","8388608\n") || !EXACT34(NS34 "/size","8388608\n") ||
        !link34(REGION34 "/of_node","../../../../../firmware/devicetree/base/pmem@e4200000") ||
        !link34(NS34 "/driver","../../../../../../bus/nd/drivers/nd_pmem")) return 7;
    if (!link34(BLOCK34,"../../devices/platform/e4200000.pmem/ndbus0/region0/namespace0.0/block/pmem0") ||
        !EXACT34(BLOCK34 "/dev","259:0\n") || !EXACT34(BLOCK34 "/size","16384\n") ||
        !EXACT34(BLOCK34 "/ro","0\n") || !EXACT34(BLOCK34 "/queue/logical_block_size","512\n")) return 8;
    constexpr size_t bytes = 3200*512*4;
    constexpr off_t offset = 0xe3940000ULL + 3200*768*4 - 0xe4200000ULL;
    static_assert(offset==655360 && offset+bytes < 8388608 && bytes%4096==0, "viewport bounds");
    static unsigned char pixels[bytes] __attribute__((aligned(4096)));
    struct stat st;
    int source = open("/strip",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if (source<0 || fstat(source,&st) || !S_ISREG(st.st_mode) || st.st_size!=bytes ||
        read(source,pixels,bytes)!=bytes || close(source)) return 9;
    // The node is not present in the cpio. Creation fails if the name exists.
    if (mknod("/dev/viewport",S_IFBLK|0600,makedev(259,0))) return 10;
    int fd = open("/dev/viewport",O_WRONLY|O_CLOEXEC|O_EXCL|O_NOFOLLOW|O_DIRECT|O_DSYNC);
    if (fd<0 || unlink("/dev/viewport")) return 11;
    uint64_t capacity = 0;
    if (fstat(fd,&st) || !S_ISBLK(st.st_mode) || st.st_rdev != makedev(259,0) ||
        ioctl(fd,BLKGETSIZE64,&capacity) || capacity!=8388608) { close(fd); return 12; }
    bool ok = pwrite(fd,pixels,bytes,offset)==bytes && !fsync(fd);
    return (!close(fd) && ok) ? 0 : 13;
}
