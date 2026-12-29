// SPDX-License-Identifier: MIT
// QEMU only. No external drives. Data and proof samples live only in a tmpfs.
#include "guard.inc"
#include "plan.h"
#include "protected.h"
using namespace volumes;
[[noreturn]] static void done(int line,unsigned c=0) {
    dprintf(1,"RESULT43 code=%u line=%d map=%u stage=%u readers=%u reads=%u checked=%u names=%u mounts=%u unmount=%u release=%u removed=%u clean=%u io=%u errno=%d\n",
        c,line,result.maps,result.which,audit43.ready,audit43.reads,audit43.checked,result.names,result.mounts,
        result.unmounted,audit43.removed,result.removed,result.cleanup,result.sys_error,errno);
    reboot(RB_AUTOBOOT);
    _exit(1);
}
#define CHECK(x) do { if (!(x)) done(__LINE__); } while (0)
int main() {
    if (!virt()) return 1;
    CHECK(!mount("tmpfs","/ram","tmpfs",MS_NODEV|MS_NOSUID|MS_NOEXEC,"size=12G,mode=0700"));
    int f=open("/ram/file",O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW,0400);
    CHECK(f>=0 && !ftruncate(f,11274289152LL));
    int in=open("/samples",O_RDONLY|O_NOFOLLOW);
    CHECK(in>=0);
    unsigned char buf[4096];
    U offset{},last=0;
    for(;;) {
        ssize_t n=read(in,&offset,8);
        if (!n) break;
        CHECK(n==8 && offset>last && !(offset%4096) && offset<=11274289152ULL-4096 &&
              read(in,buf,4096)==4096 && pwrite(f,buf,4096,offset)==4096);
        last=offset;
    }
    CHECK(!close(in) && !close(f));
    int backing=open("/ram/file",O_RDONLY|O_NOFOLLOW);
    CHECK(backing>=0 && !unlink("/ram/file"));
    dev_t parent=makedev(7,0);
    CHECK(!mknod("/dev/fixture",S_IFBLK|0400,parent));
    int loop=open("/dev/fixture",O_RDONLY|O_DIRECT|O_NOFOLLOW);
    loop_config cfg{};
    cfg.fd=backing;
    cfg.info.lo_flags=LO_FLAGS_READ_ONLY;
    cfg.block_size=4096;
    CHECK(loop>=0 && !ioctl(loop,LOOP_CONFIGURE,&cfg) && !close(backing) && !unlink("/dev/fixture"));
    const string path="/sys/class/block/loop0";
    CHECK(exact(path+"/ro","1\n") && exact(path+"/dev","7:0\n") && metadata(loop,true));
    Group group;
    auto guard=[](unsigned i) {
        if (same("/stop","mid",3) && i==4) return false;
        if (same("/stop","end",3) && i==8) return false;
        return true;
    };
    auto code=group.test(parent,path,guard);
    CHECK(!result.cleanup && result.removed==result.maps && result.mounts==result.unmounted &&
          audit43.ready==audit43.removed && items(path+"/holders") && metadata(loop,false));
    CHECK(!ioctl(loop,LOOP_CLR_FD,0) && !close(loop) && !umount("/ram"));
    done(0,code);
}
