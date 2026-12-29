// SPDX-License-Identifier: MIT
// Included in the synthetic Android 15 reference PID 1. No real modules,
// endpoints, USB controller binding, block I/O or guest command interpreter.
#include <cerrno>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

static int channel(const char *scenario)
{
    char model[64];
    static const char expected[] = "linux,dummy-virt";
    const unsigned long flags = MS_NODEV | MS_NOSUID | MS_NOEXEC;
    if (getpid()!=1 || mount("sysfs","/sys","sysfs",flags|MS_RDONLY,nullptr)) return 1;
    int fd=open("/sys/firmware/devicetree/base/model",O_RDONLY|O_NOFOLLOW);
    if (fd<0) return 2;
    ssize_t n=read(fd,model,sizeof(model));
    close(fd);
    if (n!=sizeof(expected) || memcmp(model,expected,n)) return 3;
    // The device tree is virtual. Refuse even a virtual UDC or an early UFS host.
    for (const char *p : {"/sys/class/udc", "/sys/class/scsi_host"}) {
        DIR *d=opendir(p);
        if (!d) return 4;
        errno=0;
        while (auto *e=readdir(d)) {
            if (strcmp(e->d_name,".") && strcmp(e->d_name,"..")) {
                closedir(d);
                return 5;
            }
        }
        if (errno || closedir(d)) return 6;
    }
    if (strcmp(scenario,"ok")) {
        dprintf(1,"MUYU CHANNEL skipped %s\n",scenario);
        return 0;
    }
    if (!prop || strcmp(prop,"_a") || attempts!=1) return 7;
    if (mount("configfs","/cfg","configfs",flags,nullptr)) return 8;
    if (chdir("/cfg/usb_gadget") || mkdir("lab",0700) || chdir("lab")) return 9;
    if (mkdir("functions/acm.test",0700) || mkdir("configs/c.1",0700)) return 10;
    if (symlink("/cfg/usb_gadget/lab/functions/acm.test","configs/c.1/report")) return 11;
    char buf[32];
    fd=open("UDC",O_RDONLY|O_NOFOLLOW);
    if (fd<0) return 12;
    n=read(fd,buf,sizeof(buf));
    close(fd);
    if (n!=0 && !(n==1 && buf[0]=='\n')) return 13;
    if (unlink("configs/c.1/report") || rmdir("configs/c.1") || rmdir("functions/acm.test") ||
        chdir("..") || rmdir("lab") || !access("lab",F_OK) || errno!=ENOENT ||
        chdir("/") || umount("/cfg")) return 14;
    dprintf(1,"MUYU CHANNEL configured=1 bound=0 hosts=0 released=1\n");
    return 0;
}
