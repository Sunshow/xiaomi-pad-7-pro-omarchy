// SPDX-License-Identifier: MIT
// QEMU-only fixture builder. This translation unit never enters the board initramfs.
#include <cerrno>
#include <string>
#include <linux/loop.h>
#include <sys/reboot.h>
#include <unistd.h>
#include "plan.h"
#include "volumes.h"
using namespace volumes;
static char mode[32];
static bool test(const char *s) {return !strcmp(mode,s);}
[[noreturn]] static void stop(unsigned code,int line) {
    auto &r=result;
    dprintf(1,"MODEL40 %s code=%u line=%d errno=%u last=%u lp=%u maps=%u rows=%u ro=%u edges=%u cross=%u mounts=%u names=%u unmount=%u removed=%u cleanup=%u post=%u\n",
        mode,code,line,r.sys_error,r.which,r.lp,r.maps,r.rows,r.ro,r.edges,r.cross,r.mounts,r.names,
        r.unmounted,r.removed,r.cleanup,r.post);
    reboot(RB_AUTOBOOT);
    _exit(1);
}
#define CHECK(x) do { if (!(x)) { fail(999);stop(999,__LINE__); } } while(0)
int main() {
    if (getpid()!=1 || mount("sysfs","/sys","sysfs",flags,nullptr) ||
        !exact("/sys/firmware/devicetree/base/compatible",string("linux,dummy-virt\0",17)) ||
        !exact("/sys/class/block/loop0/dev","7:0\n") ||
        !exact("/sys/class/block/loop0/size","0\n")) return 1;
    DIR *d=opendir("/sys/block");
    CHECK(d);
    while (auto e=readdir(d)) {
        const char *n=e->d_name;
        if (!strcmp(n,".") || !strcmp(n,"..")) continue;
        const char *p=!strncmp(n,"loop",4)?n+4:!strncmp(n,"ram",3)?n+3:nullptr;
        CHECK(p && *p && p[strspn(p,"0123456789")]==0);
    }
    CHECK(!closedir(d));
    int input=open("/mode",O_RDONLY|O_NOFOLLOW);
    CHECK(input>=0 && read(input,mode,sizeof(mode)-1)>0 && !close(input));
    CHECK(!mount("tmpfs","/ram","tmpfs",MS_NODEV|MS_NOSUID|MS_NOEXEC,"size=12G,mode=0700"));
    struct statfs fs{};
    CHECK(!statfs("/ram",&fs) && fs.f_type==TMPFS_MAGIC);
    int f=open("/ram/sparse",O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW,0400);
    CHECK(f>=0 && !ftruncate(f,11274289152LL));
    input=open("/content",O_RDONLY|O_NOFOLLOW);
    alignas(4096) char b[4096];
    for (int i=0;i<128;i++) {
        CHECK(read(input,b,4096)==4096);
        if (i==96 && test("lp")) b[0]^=1;
        if (i==98 && test("edge")) b[5]^=1;
        off_t pos=i<98?4096LL*(i+1):samples[i-98].offset;
        CHECK(pwrite(f,b,4096,pos)==4096);
    }
    CHECK(read(input,b,1)==0 && !close(input) && !close(f));
    f=open("/ram/sparse",O_RDONLY|O_NOFOLLOW);
    CHECK(f>=0 && !unlink("/ram/sparse") && !mknod("/dev/base",S_IFBLK|0400,makedev(7,0)));
    int loop=open("/dev/base",O_RDONLY|O_NOFOLLOW);
    loop_config cfg{};
    cfg.fd=f;
    cfg.info.lo_flags=LO_FLAGS_READ_ONLY;
    cfg.block_size=4096;
    CHECK(loop>=0 && !ioctl(loop,LOOP_CONFIGURE,&cfg) && !close(f));
    int ro=0;
    CHECK(!ioctl(loop,BLKROGET,&ro) && ro==1);
    auto get=[](){return open("/dev/base",O_EXCL|O_DIRECT|O_RDONLY|O_CLOEXEC|O_NOFOLLOW);};
    int owned=get();
    CHECK(owned>=0);
    unsigned code=metadata(owned,true)?0:490;
    if (!test("occupied")) CHECK(!close(owned));
    if (!code) {
        auto guard=[](unsigned i){return !(test("interrupt") && i==5);};
        Audit audit;
        code=audit.test(makedev(7,0),"/sys/class/block/loop0",guard);
    }
    if (test("occupied")) CHECK(!close(owned));
    CHECK(items("/sys/class/block/loop0/holders") && access("/sys/class/block/dm-0",F_OK)<0 &&
          access(dst,F_OK)<0 && access(dm_node,F_OK)<0 && access(mountpoint,F_OK)<0);
    int post=get();
    CHECK(post>=0 && (metadata(post,false)!=test("lp")) && !close(post));
    result.post=1;
    CHECK(!ioctl(loop,LOOP_CLR_FD,0) && !close(loop) && !umount("/ram"));
    stop(code,__LINE__);
}
