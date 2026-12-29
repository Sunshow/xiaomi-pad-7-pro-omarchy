// SPDX-License-Identifier: MIT
// RAM-only PID 1. Does not start Android, mount persistent storage,
// set the boot LUN, write a reboot reason or call a shell.
#include "preflight.h"
#include "plan.h"
#include "checks.h"
#include "panel.h"
#include <sys/syscall.h>
#include <ctime>
using namespace test38;

static unsigned failure(unsigned code) {
    err=errno>0 && errno<1000?unsigned(errno):999;
    return code;
}
static bool exists(const string &name) {return access(name.c_str(),F_OK)==0;}
struct System {
    bool same(const string &a,const string &b) {
        struct stat x{},y{};
        return !stat(a.c_str(),&x) && !stat(b.c_str(),&y) && x.st_dev==y.st_dev && x.st_ino==y.st_ino;
    }
    string get(const string &file) {
        char buf[2048];
        return read_input(file.c_str(),buf,sizeof(buf))?buf:"";
    }
    template<class F> bool each(const char *dir,F check) {
        DIR *d=opendir(dir);
        if (!d) return false;
        for (;;) {
            errno=0;
            auto *p=readdir(d);
            if (!p) {bool ok=!errno;return !closedir(d) && ok;}
            string n=p->d_name;
            if (n!="." && n!=".." && !check(n)) {closedir(d);return false;}
        }
    }
    bool unique() {
        unsigned matches=0;
        bool ok=each("/sys/class/block",[&](const string &n){
            string base="/sys/class/block/"+n;
            string ev=get(base+"/uevent");
            if (ev.empty()) return false;
            if (("\n"+ev).find("\nPARTNAME=super\n")!=string::npos) {
                if (base!=part) return false;
                ++matches;
            }
            return true;
        });
        return ok && matches==1;
    }
    bool clean() {
        unsigned n=0;
        bool ok=each("/sys/block",[&](const string &name) {
            if (!name.starts_with("sd")) return true;
            ++n;
            return quiet(get("/sys/block/"+name+"/stat"));
        });
        return ok && n && quiet(get(string(part)+"/stat"));
    }
    void state() {
        // Observations only. A missing platform driver is not proof of the cause.
        const char *paths[]={"/firmware/qcom_scm","/soc/rsc@17a00000","/soc/pinctrl@f000000",
            "/soc/clock-controller@100000","/soc/apps-smmu@15000000","/soc/interconnect@1500000",
            "/soc/ufsphy_mem@1d80000","/soc/ufshc@1d84000"};
        suppliers=0;
        each("/sys/bus/platform/devices",[&](const string &n){
            string base="/sys/bus/platform/devices/"+n;
            if (exists(base+"/driver")) for (unsigned i=0;i<8;++i)
                if (same(base+"/of_node",DT34+string(paths[i]))) suppliers|=1U<<i;
            return true;
        });
        storage=0;
        const char *signals[]={ctrl,"/sys/bus/platform/devices/1d84000.ufshc/driver","/sys/class/scsi_host/host0",
            disk,part,"/sys/class/block/sda32","/sys/class/block/sda33",
            "/sys/bus/platform/devices/1d84000.ufshc/attributes/boot_lun_enabled"};
        for (unsigned i=0;i<8;++i) if (exists(signals[i])) storage|=1U<<i;
    }
};

static unsigned load() {
    static_assert(sizeof(ordered)/sizeof(*ordered)==46);
    // Check all files before executing even the first one. Only this process
    // can modify the rootfs. Keep the same read-only descriptors for loading.
    int files[46];
    unsigned k=0;
    for (const auto &m:ordered) {
        ++index38;
        string name=m.name;
        if (name=="ufs_ffu" || name=="qcom_reboot_reason") return 201;
        int fd=open(("/probe/"+name+".ko").c_str(),O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        if (fd<0) return failure(202);
        struct stat st{};
        if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_nlink!=1 ||
            st.st_size!=m.bytes || (st.st_mode&0777)!=0400) return 203;
        uint32_t crc=0;
        for (off_t off=0; off<m.bytes;) {
            unsigned char b[16384];
            ssize_t n=pread(fd,b,sizeof(b),off);
            if (n<=0) return failure(204);
            crc=crc32(crc,b,n);
            off+=n;
        }
        if (crc!=m.sum) return 205;
        files[k++]=fd;
    }
    index38=0;
    for (int fd:files) {
        ++index38;
        if (!panel(100+index38)) return failure(206);
        if (syscall(SYS_finit_module,fd,"",0)) return failure(300+index38);
        if (close(fd)) return failure(207);
    }
    return 0;
}
struct SampleReader {
    int fd;
    bool page(void *b,off_t offset) {return pread(fd,b,4096,offset)==4096;}
};
static unsigned inspect(System &sys) {
    if (!panel(150)) return failure(208);
    // Asynchronous SCSI scan. No re-probing, extending the deadline or
    // substituting another disk. Never accept a partial partition list.
    for (unsigned tick=0;tick<60;++tick) {
        if (exists("/sys/class/block/sda33/partition")) break;
        usleep(100000);
    }
    sys.state();
    if (!(storage&1)) return 410;
    if (!(storage&2)) return 411;
    if (!(storage&4)) return 412;
    if (!(storage&8)) return 413;
    if ((storage&112)!=112) return 414;
    if (!(storage&128)) return 415;
    if (!panel(160)) return failure(209);
    unsigned maj=0,min=0;
    if (unsigned c=layout(sys,maj,min)) return c;
    dev_t id=makedev(maj,min);
    if (id==makedev(259,0) || mknod("/dev/sample",S_IFBLK|0400,id)) return failure(430);
    int fd=open("/dev/sample",O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_EXCL|O_DIRECT);
    if (fd<0) return failure(431);
    if (unlink("/dev/sample")) { close(fd);return 432; }
    struct stat st{};
    uint64_t bytes=0;
    int bs=0;
    unsigned code=433;
    unsigned x=0,y=0;
    if (!fstat(fd,&st) && S_ISBLK(st.st_mode) && st.st_rdev==id &&
        (fcntl(fd,F_GETFL)&O_ACCMODE)==O_RDONLY &&
        !ioctl(fd,BLKGETSIZE64,&bytes) && bytes==length &&
        !ioctl(fd,BLKSSZGET,&bs) && bs==4096 &&
        !layout(sys,x,y) && x==maj && y==min && panel(170)) {
        SampleReader reader{fd};
        code=compare(reader,pages);
        if (code==442) failure(code);
    }
    if (close(fd)) return failure(434);
    if (!sys.clean()) return 445;
    if (!code && (layout(sys,x,y) || x!=maj || y!=min)) return 446;
    return code;
}
int main() {
    if (getpid()!=1) return 1;
    bool ok=inputs();
    int rc=stripe34(ok);
    unsigned code=900+rc;
    if (rc==0) {
        System sys;
        code=panel(100)?load():210;
        if (!code) code=inspect(sys);
        else sys.state();
        if (!panel(code,true)) code=211;
    }
    if (viewport>=0 && close(viewport)) code=212;
    dprintf(1,"STORAGE38 input=%d display=%d code=%u index=%u providers=%u ufs=%u pages=%u errno=%u\n",
            int(ok),rc,code,index38,suppliers,storage,pages,err);
    if (!rc) sleep(9); // Time to read the panel.
    reboot(RB_AUTOBOOT);
    return 1;
}
