// SPDX-License-Identifier: MIT
// Disposable QEMU virt only. No input disks. Every virtual sector is
// backed by our newly created sparse file in a private tmpfs.
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/dm-ioctl.h>
#include <linux/fs.h>
#include <linux/loop.h>
#include <linux/magic.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>
#include <unistd.h>

using U = unsigned long long;
struct Row { U logical, length, physical; };
struct Partition { const char *name; int count; Row rows[4]; };
#include "plan.h"
static constexpr U cap=11274289152ULL;
static int control;
static unsigned nmap, nrow, edges, mounts;
static char mode[48];
static bool samples;
static unsigned identities;
static constexpr unsigned roflags=MS_RDONLY|MS_NODEV|MS_NOEXEC|MS_NOSUID;
static bool same(const char *path,const char *s,size_t size) {
    int fd=open(path,O_RDONLY|O_NOFOLLOW);
    if (fd<0) return false;
    char b[128];
    ssize_t n=read(fd,b,sizeof(b));
    return !close(fd) && n>0 && size==size_t(n) && !memcmp(b,s,n);
}
static bool virt() {
    if (getpid()!=1 || mount("sysfs","/sys","sysfs",roflags,nullptr) ||
        !same("/sys/firmware/devicetree/base/compatible","linux,dummy-virt",sizeof("linux,dummy-virt")) ||
        !same("/sys/class/block/loop0/dev","7:0\n",4) ||
        !same("/sys/class/block/loop0/size","0\n",2) ||
        !same("/sys/class/misc/device-mapper/dev","10:236\n",7)) return false;
    DIR *d=opendir("/sys/block");
    if (!d) return false;
    errno=0;
    while (auto *entry=readdir(d)) {
        const char *n=entry->d_name;
        if (!strcmp(n,".") || !strcmp(n,"..")) continue;
        const char *p=!strncmp(n,"loop",4)? n+4:!strncmp(n,"ram",3)? n+3:nullptr;
        if (!p || !*p || p[strspn(p,"0123456789")]) { closedir(d); return false; }
    }
    return !errno && !closedir(d);
}

[[noreturn]] static void finish(const char *reason,int line,int err) {
    dprintf(1,"LINEAR mode=%s result=%s line=%d errno=%d maps=%u rows=%u edges=%u mounts=%u\n",
        mode,reason,line,err,nmap,nrow,edges,mounts);
    reboot(RB_AUTOBOOT);
    _exit(1);
}
#define CHECK(x) do { errno=0; if (!(x)) finish("error",__LINE__,errno); } while(0)
#define MATCH(x,r) do { if (!(x)) finish(r,__LINE__,0); } while(0)
static bool test(const char *key) {return !strcmp(mode,key);}
static int make_node(const char *path,dev_t dev,bool block) {
    CHECK(!mknod(path,(block?S_IFBLK:S_IFCHR)|0600,dev));
    int f=open(path,(block?O_RDONLY:O_RDWR)|O_CLOEXEC|O_NOFOLLOW);
    struct stat st;
    CHECK(f>=0 && !fstat(f,&st) && st.st_rdev==dev);
    return f;
}
static void read_only(int f,U n) {
    int ro=0;
    U bytes=0;
    CHECK(!ioctl(f,BLKROGET,&ro) && ro==1 && !ioctl(f,BLKGETSIZE64,&bytes) && bytes==n);
}
static void mark(char *buf,U sector) {
    for(unsigned i=0;i<4096;i+=8) {
        U v=sector*512+i;
        memcpy(buf+i,&v,8);
    }
}
static int fixture() {
    CHECK(!mount("tmpfs","/ram","tmpfs",MS_NODEV|MS_NOSUID|MS_NOEXEC,"size=12G,mode=0700"));
    struct statfs fs;
    CHECK(!statfs("/ram",&fs) && fs.f_type==TMPFS_MAGIC);
    int f=open("/ram/fixture",O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW,0400);
    CHECK(f>=0 && !ftruncate(f,cap));
    for(const auto &part:plan) {
        char path[128],buf[4096];
        snprintf(path,sizeof(path),"/images/%s",part.name);
        int image=open(path,O_RDONLY|O_NOFOLLOW);
        struct stat st;
        CHECK(image>=0 && !fstat(image,&st) && S_ISREG(st.st_mode) &&
              st.st_size>0 && st.st_size<1048576 && !(st.st_size%4096));
        if(samples) {
            CHECK(st.st_size==part.count*8192);
            for(int j=0;j<part.count;++j) {
                const auto &r=part.rows[j];
                for(int k=0;k<2;k++) {
                    U sector=r.physical+(k?r.length-8:0);
                    CHECK(pread(image,buf,4096,8192*j+4096*k)==4096);
                    if (test("torn") && &part==plan && j==1 && k==0) buf[1]^=1;
                    if (test("header") && &part==plan && j==0 && k==0) buf[1024]^=1;
                    CHECK(pwrite(f,buf,4096,sector*512)==4096);
                }
            }
            CHECK(!close(image));
            continue;
        }
        for(off_t i=0;i<st.st_size;i+=4096) {
            CHECK(pread(image,buf,4096,i)==4096);
            if (test("bad-fs") && &part==plan && !i) buf[1024]^=1;
            CHECK(pwrite(f,buf,4096,part.rows[0].physical*512+i)==4096);
        }
        CHECK(!close(image));
        for(int j=0;j<part.count;++j) {
            const Row &r=part.rows[j];
            for(int k=0;k<2;k++) {
                if (!j && !k) continue;
                U sector=r.physical+(k?r.length-8:0);
                mark(buf,sector);
                if (test("cross-gap") && &part==plan && j==1 && k==0) buf[0]^=1;
                CHECK(pwrite(f,buf,4096,sector*512)==4096);
            }
        }
    }
    CHECK(!close(f));
    int backing=open("/ram/fixture",O_RDONLY|O_NOFOLLOW);
    CHECK(backing>=0 && !unlink("/ram/fixture"));
    int loop=make_node("/dev/testloop",makedev(7,0),true);
    loop_config cfg{};
    cfg.fd=backing;
    cfg.info.lo_flags=LO_FLAGS_READ_ONLY;
    cfg.block_size=4096;
    CHECK(!ioctl(loop,LOOP_CONFIGURE,&cfg) && !close(backing));
    read_only(loop,cap);
    return loop;
}
alignas(8) static unsigned char msg[8192];
static dm_ioctl *begin(const Partition &p,unsigned flags=0) {
    memset(msg,0,sizeof(msg));
    auto *m=reinterpret_cast<dm_ioctl *>(msg);
    m->version[0]=4;
    m->data_size=sizeof(msg);
    m->data_start=sizeof(*m);
    m->flags=flags;
    CHECK(strlen(p.name)<sizeof(m->name));
    strcpy(m->name,p.name);
    return m;
}
static void verify_table(const Partition &p) {
    auto *m=begin(p,DM_STATUS_TABLE_FLAG);
    CHECK(!ioctl(control,DM_TABLE_STATUS,m));
    CHECK(m->target_count==unsigned(p.count) && (m->flags&DM_READONLY_FLAG) &&
         (m->flags&DM_ACTIVE_PRESENT_FLAG) && !(m->flags&(DM_SUSPEND_FLAG|DM_BUFFER_FULL_FLAG)));
    unsigned off=0;
    for(int i=0;i<p.count;i++) {
        CHECK(m->data_start<=sizeof(msg) && off+sizeof(dm_target_spec)+64<=sizeof(msg)-m->data_start);
        auto *q=reinterpret_cast<dm_target_spec *>(msg+m->data_start+off);
        char expected[64];
        snprintf(expected,sizeof(expected),"7:0 %llu",p.rows[i].physical);
        MATCH(q->sector_start==p.rows[i].logical && q->length==p.rows[i].length &&
              !strcmp(q->target_type,"linear") && !strcmp(reinterpret_cast<char *>(q+1),expected),"table");
        off=q->next;
        nrow++;
    }
}

// Compare directory names only. Never follow, open or execute a child.
static void directory(const Partition &p, const char *dir) {
    char path[100],names[16385];
    snprintf(path,sizeof(path),"/roots/%s",p.name);
    int file=open(path,O_RDONLY|O_NOFOLLOW);
    CHECK(file>=0);
    ssize_t bytes=read(file,names,sizeof(names));
    CHECK(bytes>0 && bytes<ssize_t(sizeof(names)) && !names[bytes-1] && !close(file));
    DIR *root=opendir(dir);
    CHECK(root);
    unsigned expected=0,matched=0;
    for(ssize_t i=0;i<bytes;i++) if(!names[i]) ++expected;
    CHECK(expected>2 && expected<=64);
    bool seen[64]={};
    while (true) {
        errno=0;
        auto *entry=readdir(root);
        if (!entry) { if (errno) finish("readdir",__LINE__,errno); break; }
        unsigned idx=0;
        const char *cursor=names;
        for(;idx<expected;idx++) {
            if (!strcmp(cursor,entry->d_name)) break;
            cursor+=strlen(cursor)+1;
        }
        MATCH(idx<expected && !seen[idx],"directory");
        seen[idx]=true;
        ++matched;
    }
    CHECK(!closedir(root));
    MATCH(matched==expected,"directory");
    identities+=matched-2;
}

static void map(const Partition &p,int loop) {
    auto *m=begin(p);
    CHECK(!ioctl(control,DM_DEV_CREATE,m));
    dev_t device=m->dev;
    CHECK(major(device)>0 && major(device)!=7);
    m=begin(p,DM_READONLY_FLAG);
    m->target_count=p.count;
    unsigned pos=m->data_start;
    U sectors=0;
    for(int i=0;i<p.count;i++) {
        const Row &r=p.rows[i];
        CHECK(pos+sizeof(dm_target_spec)+64<=sizeof(msg) && sectors==r.logical);
        auto *q=reinterpret_cast<dm_target_spec *>(msg+pos);
        q->sector_start=r.logical;
        q->length=r.length;
        strcpy(q->target_type,"linear");
        U start=r.physical;
        if (test("offset") && &p==plan && i==1) start+=8;
        int n=snprintf(reinterpret_cast<char *>(q+1),64,"7:0 %llu",start);
        CHECK(n>0 && n<64);
        q->next=(sizeof(*q)+n+1+7)&~7u;
        pos+=q->next;
        sectors+=r.length;
    }
    CHECK(!ioctl(control,DM_TABLE_LOAD,m));
    CHECK(!ioctl(control,DM_DEV_SUSPEND,begin(p,DM_READONLY_FLAG)));
    verify_table(p);
    char node[64],dir[64],file[80];
    snprintf(node,sizeof(node),"/dev/%s",p.name);
    snprintf(dir,sizeof(dir),"/mnt/%s",p.name);
    snprintf(file,sizeof(file),"%s/identity",dir);
    int fd=make_node(node,device,true);
    read_only(fd,sectors*512);
    nmap++;
    char seen[4096],expected[4096];
    int data=-1;
    if (samples) {
        snprintf(file,sizeof(file),"/images/%s",p.name);
        data=open(file,O_RDONLY|O_NOFOLLOW);
        CHECK(data>=0);
    }
    for(int j=0;j<p.count;j++) {
        const Row &r=p.rows[j];
        for(int k=0;k<2;k++) {
            U offset=k?r.length-8:0;
            CHECK(pread(fd,seen,4096,(r.logical+offset)*512)==4096);
            CHECK(pread(loop,expected,4096,(r.physical+offset)*512)==4096);
            MATCH(!memcmp(expected,seen,4096),"mapping");
            if (samples) {
                CHECK(pread(data,expected,4096,8192*j+4096*k)==4096);
                MATCH(!memcmp(expected,seen,4096),"edge");
            } else if (j || k) {
                mark(expected,r.physical+offset);
                MATCH(!memcmp(expected,seen,4096),"boundary");
            }
            edges++;
        }
    }
    if (samples) {
        for(int j=1;j<p.count;j++) {
            char span[8192],wanted[8192];
            CHECK(pread(fd,span,8192,p.rows[j].logical*512-4096)==8192);
            CHECK(pread(data,wanted,8192,8192*j-4096)==8192);
            MATCH(!memcmp(span,wanted,8192),"crossing");
        }
        CHECK(!close(data));
    }
    CHECK(!close(fd) && !mkdir(dir,0700));
    MATCH(!mount(node,dir,"erofs",roflags,nullptr),"mount");
    struct statfs fs;
    struct statvfs vfs;
    CHECK(!statfs(dir,&fs) && fs.f_type==EROFS_SUPER_MAGIC_V1);
    CHECK(!statvfs(dir,&vfs) && (vfs.f_flag&ST_RDONLY));
    if (samples) directory(p,dir);
    else MATCH(same(file,p.name,strlen(p.name)),"identity");
    mounts++;
    dprintf(1,"READONLY %s rows=%d bytes=%llu\n",p.name,p.count,sectors*512);
}

int main() {
    if (!virt()) return 1;
    int input=open("/scenario",O_RDONLY|O_NOFOLLOW);
    CHECK(input>=0 && read(input,mode,sizeof(mode)-1)>0 && !close(input));
    samples=test("pages") || test("torn") || test("header") || test("different-root");
    CHECK(samples || test("normal") || test("offset") || test("cross-gap") || test("bad-fs") || test("label"));
    int loop=fixture();
    control=make_node("/dev/dm-control",makedev(10,236),false);
    for (const auto &p:plan) map(p,loop);
    CHECK(nrow==15 && nmap==8 && edges==30 && mounts==8);
    for (const auto &p:plan) {
        char dir[64];
        snprintf(dir,sizeof(dir),"/mnt/%s",p.name);
        CHECK(!umount(dir));
        CHECK(!ioctl(control,DM_DEV_REMOVE,begin(p)));
    }
    CHECK(!close(control) && !ioctl(loop,LOOP_CLR_FD,0) && !close(loop));
    CHECK(!umount("/ram"));
    if (samples) {
        CHECK(identities==103);
        dprintf(1,"ROOTS entries=%u cross_reads=7\n",identities);
    }
    finish("clean",__LINE__,0);
}
