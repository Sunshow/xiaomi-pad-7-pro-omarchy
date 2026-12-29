// SPDX-License-Identifier: MIT
// Inserted only in the offline GKI test, after the generic virt checks.
// No physical IO. No vendor init, Android service or firmware files.
#include <sys/syscall.h>
#include "ordered.h"
static void registrations() {
    CHECK(getpid()==1 && same("/sys/firmware/devicetree/base/compatible","linux,dummy-virt",
          sizeof("linux,dummy-virt")) && access("/sys/firmware/devicetree/base/soc",F_OK)<0);
    CHECK(!mount("proc","/proc","proc",roflags,nullptr));
    CHECK(!access("/proc/modules",R_OK));
    char command[4096]={};
    int args=open("/proc/cmdline",O_RDONLY|O_NOFOLLOW);
    CHECK(args>=0 && read(args,command,sizeof(command)-1)>0 && !close(args));
    CHECK(strstr(command,"muyu.lab=virt-only") && !strstr(command,"androidboot."));
    int summary=open("/proc/modules",O_RDONLY|O_NOFOLLOW);
    CHECK(summary>=0 && !read(summary,command,1) && !close(summary));
    unsigned count=0;
    static_assert(sizeof(ordered)/sizeof(*ordered)==46);
    for(const auto &entry:ordered) {
        char path[192];
        CHECK(strcmp(entry.name,"ufs_ffu") && strcmp(entry.name,"qcom_reboot_reason"));
        snprintf(path,sizeof(path),"/samples/%s.ko",entry.name);
        int f=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        struct stat s;
        CHECK(f>=0 && !fstat(f,&s) && S_ISREG(s.st_mode) && s.st_size==entry.bytes);
        dprintf(1,"TRY %s\n",entry.name);
        // Kernel policy and version checks apply. No parameters or flags.
        int rc=syscall(SYS_finit_module,f,"",0);
        int err=rc?errno:0;
        CHECK(!close(f));
        dprintf(1,"REGISTER %s errno=%d\n",entry.name,err);
        if (!rc) count++;
    }
    dprintf(1,"TOTAL accepted=%u of=46\n",count);
    CHECK(!access("/sys/class/block/loop0",F_OK));
    CHECK(access("/sys/class/block/sda",F_OK)<0 && access("/sys/class/block/mmcblk0",F_OK)<0);
}
