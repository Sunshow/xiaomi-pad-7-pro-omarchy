// SPDX-License-Identifier: MIT
// QEMU-only PID 1. Inspect sysfs. No device opens, writes, or driver overrides.
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <unistd.h>

static int property(const char *file, const char *expected) {
    char s[96]={0};
    int fd=open(file,O_RDONLY|O_CLOEXEC);
    if (fd<0) return 0;
    ssize_t n=read(fd,s,sizeof(s)-1);
    close(fd);
    if (n<=0) return 0;
    s[strcspn(s,"\n")]=0;
    return !strcmp(s,expected);
}

int main(void) {
    setvbuf(stdout,NULL,_IONBF,0);
    if (getpid()!=1 || mount("sysfs","/sys","sysfs",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL))
        return 1;
    if (!property("/sys/firmware/devicetree/base/model","linux,dummy-virt") ||
        chdir("/sys/bus/pci/devices/0000:00:01.0")) return 2;
    int ufs=property("vendor","0x1b36") && property("device","0x0013");
    int nvme=property("vendor","0x1b36") && property("device","0x0010");
    if (ufs+nvme!=1) return 3;
    const char *name=ufs?"UFS":"NVMe";
    const char *drive=ufs?"/sys/block/sda":"/sys/block/nvme0n1";
    for (int i=0;i<=10;i++) {
        char target[256]={0};
        ssize_t n=readlink("driver",target,sizeof(target)-1);
        if (n<0 && errno!=ENOENT) return 4;
        int block=access(drive,F_OK);
        if (block && errno!=ENOENT) return 5;
        printf("LAB %s t=%d driver=%s disk=%d\n",name,i,n>0?target:"none",!block);
        if (i<10) sleep(1);
    }
    puts("LAB observed");
    return reboot(RB_POWER_OFF);
}
