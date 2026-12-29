// SPDX-License-Identifier: MIT
// Standalone consumer, no Android processes, Binder or persistent properties.
// reference.inc and vendor.inc retain the notices in their original sources.
#include "reference.inc"
#include "vendor.inc"
#include "selection.h"
#include <openssl/sha.h>
#include <linux/openat2.h>
#include <sys/syscall.h>
#include <sys/statvfs.h>
#include <cerrno>
namespace selection {
static bool match(const unsigned char *sum,const char *digest) {
    const char *hex="0123456789abcdef";
    if (!digest || strlen(digest)!=64) return false;
    for(unsigned i=0;i<32;++i)
        if (hex[sum[i]>>4]!=digest[2*i] || hex[sum[i]&15]!=digest[2*i+1]) return false;
    return true;
}
bool hash(const void *data,size_t n,const char *digest) {
    unsigned char h[32];
    SHA256_CTX ctx;
    return SHA256_Init(&ctx) && SHA256_Update(&ctx,data,n) &&
           SHA256_Final(h,&ctx) && match(h,digest);
}
struct File {const char *name; size_t length; const char *digest;};
#include "files.inc"
static bool verify(const char *root,dev_t dev,const File &file) {
    int dir=open(root,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    if (dir<0) return false;
    open_how how{};
    how.flags=O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK;
    how.resolve=RESOLVE_BENEATH|RESOLVE_NO_SYMLINKS|RESOLVE_NO_XDEV;
    int fd=syscall(SYS_openat2,dir,file.name,&how,sizeof(how));
    int saved=errno;
    if (close(dir) || fd<0) {
        if(fd>=0) close(fd);
        progress.detail=unsigned(saved);return false;
    }
    struct stat st{};
    struct statvfs v{};
    constexpr unsigned ro=ST_RDONLY|ST_NOSUID|ST_NODEV|ST_NOEXEC;
    unsigned char h[32], buf[16384];
    SHA256_CTX ctx;
    bool ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_dev==dev &&
        st.st_size==off_t(file.length) && file.length>0 && file.length<=4*1024*1024 &&
        (!dev || (!fstatvfs(fd,&v) && (v.f_flag&ro)==ro)) && SHA256_Init(&ctx);
    for(size_t at=0;ok && at<file.length;) {
        ssize_t n=read(fd,buf,std::min(sizeof(buf),file.length-at));
        if (n<=0 || !SHA256_Update(&ctx,buf,n)) {ok=false;break;}
        at+=n;
    }
    ok=ok && !read(fd,buf,1) && SHA256_Final(h,&ctx) && match(h,file.digest);
    return !close(fd) && ok;
}

unsigned before(unsigned char a,unsigned char b,const char *const *names) {
    if (getpid()!=1 || prop || attempts || progress.early ||
        !get_file("/proc/bootconfig",cfg,sizeof(cfg)) || !get_file("/proc/cmdline",cmd,sizeof(cmd)) ||
        !contains(cfg,"androidboot.slot_suffix = \"_a\"\n") ||
        !contains(cfg,"androidboot.force_normal_boot = \"0\"\n") ||
        !contains(cfg,"androidboot.hardware = \"qcom\"\n") ||
        !contains(cfg,"androidboot.fstab_suffix = \"default\"\n") ||
        strstr(cmd,"androidboot.") || strstr(cfg,"androidboot.android_dt_dir") ||
        strstr(cmd,"rdinit=") || !contains(cmd,"init=/init ") ||
        !access("/sys/firmware/devicetree/base/firmware/android",F_OK) || errno!=ENOENT)
        return 601;
    if (a!=0x72 || b!=0x67 || is_dt_compatible()) return 602;
    flags[0]=a;
    flags[1]=b;
    std::string from_cfg;
    auto mode=GetBootMode(cmd,cfg);
    if (!android::fs_mgr::GetBootconfigFromString(cfg,"androidboot.slot_suffix",&from_cfg) ||
        mode!=BootMode::NORMAL_MODE || IsRecoveryMode() || InRecovery() || ForceNormalBoot(cmd,cfg) ||
        GetModuleLoadList(mode,"/lib/modules")!="modules.load" || from_cfg!="_a" ||
        fs_mgr_get_slot_suffix()!=from_cfg) return 603;
    progress.early=1;
    if (GetFstabPath()!="/first_stage_ramdisk/fstab.qcom") return 604;
    int fd=open("/first_stage_ramdisk/fstab.qcom",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if (fd<0) return 605;
    struct stat st{};
    unsigned char data[16384];
    bool ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size==off_t(early_table.length) &&
        early_table.length<sizeof(data) && read(fd,data,sizeof(data))==st.st_size &&
        hash(data,early_table.length,early_table.digest);
    if (close(fd) || !ok) return 606;
    auto list=base;
    if (list.size()!=19 || !fs_mgr_update_for_slotselect(&list)) return 607;
    std::set<std::string> expected(names,names+8),selected;
    for(size_t i=0;i<list.size();i++) {
        auto &r=list[i];
        if (r.blk_device!=base[i].blk_device+from_cfg) return 608;
        if(!base[i].logical_partition_name.empty()) {
            if(r.logical_partition_name!=r.blk_device) return 609;
            selected.insert(r.blk_device);
        }
    }
    progress.logical=selected.size();
    if (selected.size()!=8 || selected!=expected) return 610;
    return 0;
}

unsigned after(dev_t system,dev_t vendor_dev) {
    if (!system || !vendor_dev || system==vendor_dev || progress.logical!=8 ||
        attempts || prop || is_dt_compatible()) return 611;
    ProcessKernelDt();
    ProcessKernelCmdline();
    ProcessBootconfig();
    if (!prop || attempts!=1 || strcmp(prop,"_a") || fs_mgr_get_slot_suffix()!="_a") return 612;
    progress.late=1;
    int current=get_current_slot(), active=get_active_boot_slot();
    progress.current=current+1;
    progress.next=active+1;
    for(unsigned i=0;i<2;++i)
        if (is_slot_marked_successful(i)==1) progress.ok|=1U<<i;
    if(current!=0 || active!=1 || progress.ok!=3) return 613;
    for (auto &file:vendor_files) {
        if (!verify("/tree/vendor",vendor_dev,file)) return 620+progress.files;
        ++progress.files;
    }
    for (auto &file:system_files) {
        if (!verify("/tree/system",system,file)) return 620+progress.files;
        ++progress.files;
    }
    auto late=vendor;
    if (late.size()!=19 || !fs_mgr_update_for_slotselect(&late)) return 640;
    auto early=select(late,MOUNT_MODE_EARLY),data=select(late,MOUNT_MODE_LATE);
    const std::string basepath="/dev/block/bootdevice/by-name/";
    if (early!=std::set<std::string>{basepath+"modem_a",basepath+"bluetooth_a",basepath+"dsp_a"} ||
        data!=std::set<std::string>{basepath+"userdata"}) return 641;
    progress.checks=1;
    return 0;
}
} // namespace selection
