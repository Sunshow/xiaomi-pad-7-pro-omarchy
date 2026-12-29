// SPDX-License-Identifier: MIT
// Inert PID 1 for two QEMU guests. No block devices or Android userspace.
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

static const char stamp[] = "MUYU QEMU 32 " RUN_ID " fstab=Q a/a/a/b\n";

static int virt_only(void)
{
    static const char want[] = "linux,dummy-virt";
    char model[64] = {0};
    if (getpid() != 1 || mount("sysfs", "/sys", "sysfs", MS_NOSUID|MS_NODEV|MS_NOEXEC, NULL))
        return 0;
    int fd = open("/sys/firmware/devicetree/base/model", O_RDONLY | O_NOFOLLOW);
    if (fd < 0) return 0;
    ssize_t n = read(fd, model, sizeof(model));
    close(fd);
    return n == sizeof(want) && !memcmp(model, want, sizeof(want));
}

#ifdef SENDER
static int note_result(void)
{
    if (!virt_only()) return 1;
    FILE *device = fopen("/sys/class/pmsg/pmsg0/dev", "r");
    if (!device) return 2;
    unsigned maj, min;
    int parsed = fscanf(device, "%u:%u", &maj, &min);
    fclose(device);
    if (parsed != 2 || !maj || min || mknod("/dev/pmsg0", S_IFCHR|0600, makedev(maj, min)))
        return 3;
    int fd = open("/dev/pmsg0", O_WRONLY|O_NOFOLLOW);
    if (fd < 0) return 4;
    ssize_t n = write(fd, stamp, sizeof(stamp)-1);
    close(fd);
    return n == sizeof(stamp)-1 ? 0 : 5;
}
#else
static int receive(void)
{
    if (!virt_only()) return 1;
    if (mount("pstore", "/pstore", "pstore", MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC, NULL))
        return 2;
    int fd = open("/pstore/pmsg-ramoops-0", O_RDONLY|O_NOFOLLOW);
    if (fd < 0) return 3;
    char buf[sizeof(stamp)];
    ssize_t n = read(fd, buf, sizeof(buf));
    close(fd);
    if (n != sizeof(stamp)-1) return 4;
    return memcmp(buf, stamp, sizeof(stamp)-1) ? 5 : 0;
}

int main(void)
{
    if (getpid() != 1) return 1;
    int rc = receive();
    int fd = open("/dev/kmsg", O_WRONLY|O_NOFOLLOW);
    if (fd >= 0) {
        dprintf(fd, "MUYU QEMU return status=%d\n", rc);
        close(fd);
    }
    for (;;) pause();
}
#endif
