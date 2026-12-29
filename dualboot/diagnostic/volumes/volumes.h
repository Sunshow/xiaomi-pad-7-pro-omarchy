// SPDX-License-Identifier: MIT
// One local read-only linear table at a time. No paths, offsets or table
// descriptions from boot arguments. No persistent device is opened for writes.
#pragma once
#include <linux/dm-ioctl.h>
#include <linux/fs.h>
#include <linux/magic.h>
#include <sys/statvfs.h>
#include <sys/statfs.h>
#include <sys/mount.h>
#include <sys/ioctl.h>
#include <sys/sysmacros.h>
#include <sys/stat.h>
#include <dirent.h>
#include <fcntl.h>
#include <unistd.h>
#include <cstring>
#include <cstdio>
#include <string>
#include <zlib.h>

namespace volumes {
using U=unsigned long long;
using std::string;
struct Row { U logical,length,physical; };
struct Partition { const char *name; unsigned count; Row rows[4]; };
#include "manifest.h"
static_assert(sizeof(plan)/sizeof(*plan)==8);
constexpr unsigned flags=MS_RDONLY|MS_NODEV|MS_NOSUID|MS_NOEXEC;
constexpr char map_name[]="muyu-readcheck";
constexpr char dst[]="/dev/readcheck";
constexpr char mountpoint[]="/readcheck";
constexpr char dm_node[]="/dev/test-control";
struct Result {
    unsigned lp=0,maps=0,rows=0,edges=0,cross=0,ro=0,mounts=0,names=0,
             unmounted=0,removed=0,cleanup=0,post=0,which=0,sys_error=0;
};
inline Result result;
inline unsigned fail(unsigned code) {
    result.sys_error=errno>0 && errno<1000 ? errno:0;
    return code;
}
inline bool exact(const string &path,const string &s) {
    char b[128];
    int f=open(path.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if (f<0) return false;
    ssize_t n=read(f,b,sizeof(b));
    return !close(f) && n>0 && size_t(n)==s.size() && !memcmp(b,s.data(),s.size());
}
inline bool items(const string &path,const string &only="") {
    DIR *d=opendir(path.c_str());
    if (!d) return false;
    unsigned count=0;
    bool valid=true;
    for (;;) {
        errno=0;
        auto *e=readdir(d);
        if (!e) {if (errno) valid=false;break;}
        string n=e->d_name;
        if (n=="." || n=="..") continue;
        if (n!=only || ++count>1) { valid=false; break; }
    }
    return !closedir(d) && valid && count==unsigned(!only.empty());
}
inline string number(dev_t id) {
    return std::to_string(major(id))+":"+std::to_string(minor(id));
}
inline bool exists_same(const string &a,const string &b) {
    struct stat x{},y{};
    return !stat(a.c_str(),&x) && !stat(b.c_str(),&y) && x.st_dev==y.st_dev && x.st_ino==y.st_ino;
}
inline bool metadata(int fd,bool first) {
    constexpr size_t n=98*4096;
    alignas(4096) static unsigned char actual[n],wanted[n];
    uLongf bytes=n;
    if (uncompress(wanted,&bytes,reference_lp,sizeof(reference_lp))!=Z_OK ||
        bytes!=n || pread(fd,actual,n,4096)!=ssize_t(n)) return false;
    for (size_t pos=0;pos<n;pos+=4096) {
        if (memcmp(wanted+pos,actual+pos,4096)) return false;
        if (first) ++result.lp;
    }
    return true;
}
inline bool expected(const void *page,U sector) {
    for (const auto &s:samples)
        if (U(s.offset)==sector*512) return crc32(0,static_cast<const Bytef *>(page),4096)==s.sum;
    return false;
}
inline unsigned boundary(int fd,const Partition &p) {
    alignas(4096) unsigned char buf[8192];
    for (unsigned i=0;i<p.count;++i) {
        const auto &r=p.rows[i];
        for (U delta:{0ULL,r.length-8}) {
            if (pread(fd,buf,4096,(r.logical+delta)*512)!=4096) return fail(531);
            if (!expected(buf,r.physical+delta)) return 532;
            ++result.edges;
        }
        if (!i) continue;
        const auto &prev=p.rows[i-1];
        if (pread(fd,buf,8192,r.logical*512-4096)!=8192) return fail(533);
        if (!expected(buf,prev.physical+prev.length-8) || !expected(buf+4096,r.physical)) return 534;
        ++result.cross;
    }
    return 0;
}
// Compare directory entries only. No lookup or open below the root.
inline bool directory(unsigned index,dev_t id) {
    DIR *dir=opendir(mountpoint);
    if (!dir) return false;
    struct stat sb{};
    struct statfs fs{};
    int fd=dirfd(dir);
    bool good=fd>=0 && !fstat(fd,&sb) && sb.st_dev==id && !fstatfs(fd,&fs) &&
              fs.f_type==EROFS_SUPER_MAGIC_V1 && (fs.f_flags&flags)==flags;
    bool seen[64]={};
    auto input=root_names[index];
    const size_t len=root_sizes[index];
    unsigned count=0,total=0;
    for (size_t p=0;p<len;++p) total+=input[p]==0;
    good=good && total>2 && total<=64 && len<sizeof(root_names[0]) && !input[len-1];
    while (good) {
        errno=0;
        auto *e=readdir(dir);
        if (!e) {if (errno) good=false;break;}
        const char *s=reinterpret_cast<const char *>(input);
        unsigned k=0;
        while (k<total && strcmp(s,e->d_name)) {s+=strlen(s)+1;++k;}
        if (k==total || seen[k]) { good=false;break; }
        seen[k]=true;
        ++count;
    }
    if (closedir(dir) || !good || count!=total) return false;
    result.names+=total-2;
    return true;
}
struct Audit {
    int ctl=-1,fd=-1;
    bool created=false,node=false,mounted=false;
    dev_t target=0;
    alignas(8) unsigned char msg[4096];
    dm_ioctl *begin(unsigned bits=0) {
        memset(msg,0,sizeof(msg));
        auto *m=reinterpret_cast<dm_ioctl *>(msg);
        m->version[0]=4;
        m->data_size=sizeof(msg);
        m->data_start=sizeof(*m);
        m->flags=bits;
        strcpy(m->name,map_name);
        return m;
    }
    bool table(const Partition &p,const string &parent) {
        auto *m=begin(DM_STATUS_TABLE_FLAG);
        constexpr unsigned needed=DM_ACTIVE_PRESENT_FLAG|DM_READONLY_FLAG;
        if (ioctl(ctl,DM_TABLE_STATUS,m) || m->dev!=target || m->target_count!=p.count ||
            (m->flags&needed)!=needed || (m->flags&(DM_SUSPEND_FLAG|DM_BUFFER_FULL_FLAG|DM_INACTIVE_PRESENT_FLAG)) ||
            m->data_start<sizeof(*m) || m->data_size>sizeof(msg) || m->data_start>=m->data_size ||
            m->data_start%8) return false;
        unsigned off=0;
        const unsigned cap=m->data_size-m->data_start;
        for (unsigned i=0;i<p.count;++i) {
            const auto &r=p.rows[i];
            string text=parent+" "+std::to_string(r.physical);
            if (off>cap || off%8 || sizeof(dm_target_spec)+text.size()+1>cap-off) return false;
            auto *q=reinterpret_cast<dm_target_spec *>(msg+m->data_start+off);
            if (q->sector_start!=r.logical || q->length!=r.length || q->status ||
                memcmp(q->target_type,"linear",7) || memcmp(q+1,text.c_str(),text.size()+1)) return false;
            if (i+1<p.count && q->next<off+sizeof(*q)+text.size()+1) return false;
            off=q->next;
        }
        return true;
    }
    unsigned map(unsigned index,dev_t parent,const string &base) {
        const auto &p=plan[index];
        string id=number(parent);
        auto *m=begin(DM_READONLY_FLAG);
        if (ioctl(ctl,DM_DEV_CREATE,m)) return fail(511);
        target=m->dev;
        created=true;
        if (!major(target) || major(target)==major(parent) || minor(target)!=0 ||
            strcmp(m->name,map_name)) return 512;
        m=begin(DM_READONLY_FLAG);
        unsigned pos=m->data_start;
        U sectors=0;
        if (!p.count || p.count>4) return 513;
        m->target_count=p.count;
        for (unsigned i=0;i<p.count;++i) {
            const auto &r=p.rows[i];
            if (r.logical!=sectors || r.length<16 || r.physical<2048 ||
                r.physical>=22020096 || r.length>22020096-r.physical ||
                ((r.physical|r.length)&7) || pos+sizeof(dm_target_spec)+64>sizeof(msg)) return 514;
            auto *q=reinterpret_cast<dm_target_spec *>(msg+pos);
            q->sector_start=r.logical;
            q->length=r.length;
            strcpy(q->target_type,"linear");
            int n=snprintf(reinterpret_cast<char *>(q+1),64,"%s %llu",id.c_str(),r.physical);
            if (n<=0 || n>=64) return 515;
            q->next=(sizeof(*q)+n+1+7)&~7u;
            pos+=q->next;
            sectors+=r.length;
        }
        if (ioctl(ctl,DM_TABLE_LOAD,m)) return fail(516);
        if (ioctl(ctl,DM_DEV_SUSPEND,begin(DM_READONLY_FLAG))) return fail(517);
        if (!table(p,id)) return fail(518);
        string block="/sys/class/block/dm-0";
        if (!exact(block+"/dm/name",string(map_name)+"\n") ||
            !exact(block+"/dev",number(target)+"\n") || !exact(block+"/ro","1\n") ||
            !exists_same(block,"/sys/dev/block/"+number(target)) || !items(block+"/holders") ||
            !items(base+"/holders","dm-0") || !exists_same(base+"/holders/dm-0",block) ||
            !items(block+"/slaves",base.substr(base.rfind('/')+1)) ||
            !exists_same(block+"/slaves/"+base.substr(base.rfind('/')+1),base)) return 519;
        ++result.maps;
        result.rows+=p.count;
        if (mknod(dst,S_IFBLK|0400,target)) return fail(520);
        node=true;
        fd=open(dst,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_DIRECT);
        if (fd<0) return fail(521);
        int ro=0,bs=0;
        U bytes=0;
        struct stat st{};
        if (fstat(fd,&st) || !S_ISBLK(st.st_mode) || st.st_rdev!=target ||
            ioctl(fd,BLKROGET,&ro) || ro!=1 || ioctl(fd,BLKGETSIZE64,&bytes) || bytes!=sectors*512 ||
            ioctl(fd,BLKSSZGET,&bs) || bs!=4096) return fail(522);
        ++result.ro;
        if (unsigned code=boundary(fd,p)) return code;
        if (mount(dst,mountpoint,"erofs",flags,nullptr)) return fail(541);
        mounted=true;
        ++result.mounts;
        if (!directory(index,target)) return fail(542);
        if (!table(p,id) || ioctl(fd,BLKROGET,&ro) || ro!=1) return fail(543);
        return 0;
    }
    bool release() {
        if (mounted) {
            if (umount(mountpoint)) result.cleanup|=1;
            else {++result.unmounted;mounted=false;}
        }
        if (fd>=0) { if (close(fd)) result.cleanup|=2; fd=-1; }
        if (!mounted && node) {
            if (unlink(dst)) result.cleanup|=4;
            else node=false;
        }
        if (created && !mounted) {
            if (ioctl(ctl,DM_DEV_REMOVE,begin())) result.cleanup|=8;
            else {created=false;++result.removed;}
        }
        return !result.cleanup;
    }
    template<class Guard> unsigned test(dev_t parent,const string &base,Guard &guard) {
        if (!exact("/sys/class/misc/device-mapper/dev","10:236\n") ||
            !exists_same("/sys/dev/char/10:236","/sys/class/misc/device-mapper") ||
            !items(base+"/holders") || mkdir(mountpoint,0700)) return fail(501);
        if (mknod(dm_node,S_IFCHR|0400,makedev(10,236))) return fail(502);
        ctl=open(dm_node,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        if (unlink(dm_node)) result.cleanup|=16;
        struct stat st{};
        unsigned code=0;
        if (ctl<0 || fstat(ctl,&st) || !S_ISCHR(st.st_mode) || st.st_rdev!=makedev(10,236) ||
            ioctl(ctl,DM_VERSION,begin()) || result.cleanup) code=fail(503);
        for (unsigned i=0;!code && i<8;++i) {
            result.which=i+1;
            if (!guard(i) || !items(base+"/holders") || !exact(base+"/dev",number(parent)+"\n")) {code=504;break;}
            errno=0;
            code=map(i,parent,base);
            if (!release() || !items(base+"/holders")) {
                if (!code) code=551;
                break;
            }
        }
        if (ctl>=0 && close(ctl)) result.cleanup|=32;
        if (rmdir(mountpoint)) result.cleanup|=64;
        if (!code && (result.cleanup || result.maps!=8 || result.rows!=15 || result.edges!=30 ||
            result.cross!=7 || result.ro!=8 || result.mounts!=8 || result.names!=103 ||
            result.unmounted!=8 || result.removed!=8)) code=552;
        return code;
    }
};
} // namespace volumes
