// SPDX-License-Identifier: MIT
// Diskless validation under QEMU. strip.cc rejects any real platform and any
// SCSI host. No module probing or disk mounts. Real EFI only compares bytes.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/reboot.h>
#include <unistd.h>
#include "strip.cc"

static bool read_input(const char *path, char *data, size_t cap) {
    int f=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if (f<0) return false;
    size_t n=0;
    while (n<cap-1) {
        ssize_t r=read(f,data+n,cap-1-n);
        if (r<0) { close(f); return false; }
        if (!r) break;
        n+=size_t(r);
    }
    data[n]=0;
    return close(f)==0 && n && n<cap-1 && strlen(data)==n;
}
static bool inputs() {
    char cfg[4096],cmd[4096];
    if (mount("proc","/proc","proc",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,nullptr) ||
        !read_input("/proc/bootconfig",cfg,sizeof(cfg)) ||
        !read_input("/proc/cmdline",cmd,sizeof(cmd)) ||
        strstr(cmd,"androidboot.") || strstr(cmd,"rdinit=") ||
        access("/lib/modules",F_OK)==0 || access("/system",F_OK)==0 ||
        access("/vendor",F_OK)==0 || access("/sbin",F_OK)==0) return false;
    constexpr char key[]="androidboot.slot_suffix";
    const char *p=strstr(cfg,key);
    const char *s="androidboot.slot_suffix = \"_a\"\n";
    return p && (p==cfg || p[-1]=='\n') && !strncmp(p,s,strlen(s)) &&
           !strstr(p+1,key) && !strstr(cfg,"androidboot.slot =") &&
           strstr(cfg,"androidboot.force_normal_boot = \"0\"\n");
}
int main() {
    if (getpid()!=1) return 1;
    bool ok=inputs();
    int rc=stripe34(ok);
    dprintf(1,"DISKLESS36 input=%d display=%d\n",int(ok),rc);
    if (!rc) sleep(4);
    reboot(RB_AUTOBOOT);
    return 1;
}
