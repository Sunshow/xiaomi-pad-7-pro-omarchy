// SPDX-License-Identifier: MIT
// QEMU-only. Both loops and all sectors in this test are created here.
// Reproduce the access modes of the reader without executing vendor code.
#include <initializer_list>
#include <sys/prctl.h>
#include "fixture.inc"
#include "policy.inc"
#include "state.h"

static const char *view="/dev/query";
static constexpr int last=size/unit-1;
static constexpr int backup=(last-6)*unit;
static void limit() {
    MUST(!mknod("/dev/special",S_IFCHR|0600,makedev(1,5)));
    MUST(!mkdir("/groups",0700) &&
         !mount("none","/groups","cgroup2",MS_NOSUID|MS_NOEXEC|MS_NODEV,nullptr));
    int cg=open("/groups",O_RDONLY|O_CLOEXEC|O_DIRECTORY|O_NOFOLLOW);
    MUST(cg>=0);
    int prog=policy(cg);
    MUST(prog>=0 && !close(prog) && !close(cg) && !umount("/groups"));
    for (const char *p:{paths[0],paths[1],paths[2],"/dev/special"}) {
        for(int mode:{O_RDWR,O_WRONLY,O_RDWR|O_DSYNC}) {
            int f=open(p,mode|O_NOFOLLOW|O_CLOEXEC);
            int error=errno;
            MUST(f<0 && error==EPERM);
        }
    }
    int f=open("/dev/special",O_RDONLY|O_CLOEXEC);
    int error=errno;
    MUST(f<0 && error==EPERM);
}
static void attach() {
    MUST(same("/sys/block/loop1/dev","7:1\n",4) && same("/sys/block/loop1/size","0\n",2));
    MUST(!mknod(view,S_IFBLK|0600,makedev(7,1)));
    int f=open(view,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    int parent=open(paths[0],O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_DIRECT);
    MUST(f>=0 && parent>=0 && (fcntl(parent,F_GETFL)&O_ACCMODE)==O_RDONLY);
    loop_config c{};
    c.fd=parent;
    c.block_size=unit;
    c.info.lo_flags=LO_FLAGS_READ_ONLY|LO_FLAGS_DIRECT_IO;
    MUST(!ioctl(f,LOOP_CONFIGURE,&c));
    loop_info64 info{};
    MUST(!ioctl(f,LOOP_GET_STATUS64,&info) && info.lo_rdevice==makedev(7,0) &&
         info.lo_offset==0 && !info.lo_sizelimit &&
         (info.lo_flags&c.info.lo_flags)==c.info.lo_flags);
    MUST(!close(parent) && !close(f));
}
static int reader(const char *path,int mode,dev_t dev) {
    int f=open(path,mode|O_NOFOLLOW|O_CLOEXEC);
    unsigned long long bytes=0;
    int ro=-1, sector=0;
    struct stat st{};
    MUST(f>=0 && !fstat(f,&st) && st.st_rdev==dev &&
         S_ISBLK(st.st_mode) && (fcntl(f,F_GETFL)&O_ACCMODE)==(mode&O_ACCMODE) &&
         !ioctl(f,BLKROGET,&ro) && ro==(dev==makedev(7,1)) &&
         !ioctl(f,BLKGETSIZE64,&bytes) && bytes==size &&
         !ioctl(f,BLKSSZGET,&sector) && sector==unit);
    return f;
}
static boot_query::State query() {
    using boot_query::Copy;
    int v=reader(view,O_RDWR,makedev(7,1));
    int source=reader(paths[0],O_RDONLY|O_DIRECT,makedev(7,0));
    alignas(unit) Copy a{}, b{};
    alignas(unit) unsigned char bytes[3*unit];
    for (auto *copy:{&a,&b}) {
        off_t header=copy==&a?unit:size-unit;
        off_t body=copy==&a?2*unit:backup;
        for(int what:{0,1}) {
            off_t offset=what?body:header;
            auto *where=what?copy->entries:copy->header;
            int len=what?3*unit:unit;
            MUST(lseek(v,offset,SEEK_SET)==offset && read(v,where,len)==len);
            MUST(pread(source,bytes,len,offset)==len && !memcmp(bytes,where,len));
        }
    }
    MUST(!close(v) && !close(source));
    return boot_query::parse(a,b,last);
}
static void rejected() {
    // Both modes may open, but no write should succeed on the read-only loop.
    // Test only the four table regions on the synthetic disk.
    for(int flags:{O_RDWR,O_RDWR|O_DSYNC}) {
        int fd=reader(view,flags,makedev(7,1));
        for(int where:{unit,2*unit,backup,last*unit}) {
            int result=attempt(fd,where,99);
            MUST(result==-EPERM || result==-EROFS);
        }
        MUST(!close(fd));
    }
}
static void fat() {
    const char msg[]="query-test\n";
    MUST(!mkdir("/files",0700));
    for (int i=0;i<2;++i) {
        MUST(!mount(paths[3],"/files","vfat",MS_NOSUID|MS_NODEV|MS_NOEXEC,nullptr));
        struct statvfs st{};
        MUST(!statvfs("/files",&st) && !(st.f_flag&ST_RDONLY));
        int fd=open("/files/proof",i?O_RDONLY:O_CREAT|O_WRONLY|O_EXCL,0600);
        MUST(fd>=0);
        if (i) {
            char out[sizeof(msg)+1];
            MUST(read(fd,out,sizeof(out))==sizeof(msg) && !memcmp(out,msg,sizeof(msg)));
        } else {
            MUST(write(fd,msg,sizeof(msg))==sizeof(msg) && !fsync(fd));
        }
        MUST(!close(fd));
        rejected();
        MUST(!umount("/files"));
    }
}
int main() {
    if (!virt()) return 1;
    int backing=make_fixture();
    const bool listed=handle[1]>0;
    for (int i=0;i<(listed?4:1);i++) MUST(!close(handle[i]));
    MUST(!close(backing));
    attach();
    if (listed) limit();
    auto state=query();
    if (!listed) MUST(state==boot_query::invalid);
    if (state!=boot_query::invalid) fat();
    MUST(query()==state);
    if (listed) for (const char *p:{paths[1],paths[2]}) {
        int f=open(p,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
        unsigned char page[unit];
        MUST(f>=0 && read(f,page,unit)==unit && boot_query::zero(page,unit) && !close(f));
    }
    if (state==boot_query::invalid) dprintf(1,"READ invalid\n");
    else dprintf(1,"READ %c/%u/%u\n",state.active,state.successful,state.unbootable);
    for (auto p:{view,paths[0]}) {
        int fd=open(p,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
        MUST(fd>=0 && !ioctl(fd,LOOP_CLR_FD,0) && !close(fd));
    }
    MUST(!umount("/ram") && same("/sys/block/loop1/size","0\n",2) &&
         same("/sys/block/loop0/size","0\n",2));
    if (!listed) dprintf(1,"QUERY missing-partitions rw_mounts=0 cleanup=2\n");
    else if (state==boot_query::invalid) dprintf(1,"QUERY matches=8 rejected=0 rw_mounts=0 cleanup=2\n");
    else dprintf(1,"QUERY matches=8 rejected=16 rw_mounts=2 cleanup=2\n");
    stop(0,0);
}
