// SPDX-License-Identifier: MIT
// Only a freshly configured read-only loop can be mounted. Never mount the
// physical device directly. Keep the underlying read-only file open.
#pragma once
#include "selection.h"
#include <linux/loop.h>
#include <linux/fs.h>
#include <linux/magic.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/sysmacros.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <string>
#include <cerrno>

namespace selection {
constexpr unsigned options=MS_RDONLY|MS_NODEV|MS_NOSUID|MS_NOEXEC;
struct Part {const char *name; unsigned num,start,sectors; const char *sha;};
static const Part parts[]={
#include "heads.inc"
};
static_assert(sizeof(parts)/sizeof(*parts)==3);
static constexpr const char *targets[]={"/tree/vendor/dsp","/tree/vendor/firmware_mnt","/tree/vendor/bt_firmware"};
static bool at(const char *where,dev_t dev) {
    struct stat st{};
    return !lstat(where,&st) && S_ISDIR(st.st_mode) && st.st_dev==dev;
}
static bool block(int fd,dev_t dev,uint64_t bytes,bool ro) {
    struct stat st{};
    uint64_t size=0;
    int bs=0,flag=0;
    return fd>=0 && !fstat(fd,&st) && S_ISBLK(st.st_mode) && st.st_rdev==dev &&
        (fcntl(fd,F_GETFL)&O_ACCMODE)==O_RDONLY &&
        !ioctl(fd,BLKSSZGET,&bs) && bs==4096 && !ioctl(fd,BLKGETSIZE64,&size) && size==bytes &&
        (!ro || (!ioctl(fd,BLKROGET,&flag) && flag==1));
}
static bool head(int fd,const Part &part) {
    alignas(4096) unsigned char b[4096];
    return pread(fd,b,sizeof(b),0)==sizeof(b) && hash(b,sizeof(b),part.sha);
}
struct Firmware {
    int source=-1,loop=-1;
    dev_t original=0,id=0;
    bool attached=false,mounted=false,node=false;
    std::string path;
    bool verified(unsigned i) {
        struct statvfs v{};
        struct statfs fs{};
        loop_info64 info{};
        constexpr unsigned need=LO_FLAGS_READ_ONLY|LO_FLAGS_DIRECT_IO;
        auto n=uint64_t(parts[i].sectors)*512;
        return attached && block(source,original,n,false) && block(loop,id,n,true) &&
               !ioctl(loop,LOOP_GET_STATUS64,&info) &&
               info.lo_rdevice==original && (info.lo_flags&need)==need &&
               !info.lo_offset && !info.lo_sizelimit && head(loop,parts[i]) &&
               (!mounted || (at(targets[i],id) && !statvfs(targets[i],&v) &&
                (v.f_flag&options)==options && !statfs(targets[i],&fs) &&
                fs.f_type==(i?MSDOS_SUPER_MAGIC:EXT4_SUPER_MAGIC)));
    }
    unsigned mount_one(unsigned i,dev_t vendor_dev) {
        const auto &p=parts[i];
        if (!at(targets[i],vendor_dev) || !block(source,original,uint64_t(p.sectors)*512,false) ||
            !head(source,p)) return 1;
        ++progress.parts;
        path="/dev/inspect-loop"+std::to_string(i);
        id=makedev(7,8+i);
        if (mknod(path.c_str(),S_IFBLK|0400,id)) return 2;
        node=true;
        loop=open(path.c_str(),O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        struct stat st{};
        uint64_t bytes=1;
        loop_info64 status{};
        if (loop<0 || fstat(loop,&st) || !S_ISBLK(st.st_mode) || st.st_rdev!=id ||
            ioctl(loop,BLKGETSIZE64,&bytes) || bytes ||
            ioctl(loop,LOOP_GET_STATUS64,&status)!=-1 || errno!=ENXIO) return 3;
        loop_config c{};
        c.fd=source;
        c.block_size=4096;
        c.info.lo_flags=LO_FLAGS_READ_ONLY|LO_FLAGS_DIRECT_IO;
        if(ioctl(loop,LOOP_CONFIGURE,&c)) return 4;
        attached=true;
        if(!verified(i)) return 5;
        if (mount(path.c_str(),targets[i],i?"vfat":"ext4",options,i?"utf8":"noload")) return 6;
        mounted=true;
        ++progress.mounted;
        if (unlink(path.c_str())) return 7;
        node=false;
        return verified(i)?0:8;
    }
    void release(unsigned i,dev_t vendor_dev) {
        if (mounted) {
            if (umount(targets[i])) progress.cleanup|=1;
            else {
                mounted=false;
                ++progress.unmounted;
                if(!at(targets[i],vendor_dev)) progress.cleanup|=2;
            }
        }
        if(node && unlink(path.c_str())) progress.cleanup|=4;
        if (attached && !mounted) {
            uint64_t size=1;
            if(ioctl(loop,LOOP_CLR_FD,0) || ioctl(loop,BLKGETSIZE64,&size) || size) progress.cleanup|=8;
            else ++progress.released;
        }
        if(loop>=0 && close(loop)) progress.cleanup|=16;
        if(source>=0 && close(source)) progress.cleanup|=32;
    }
};
template<class Reader> unsigned firmware(dev_t vendor_dev,Reader &reader) {
    Firmware list[3];
    unsigned code=0;
    if(progress.checks!=1) return 643;
    for(unsigned i=0;i<3;++i) {
        errno=0;
        auto &u=list[i];
        if (!reader(i,u.source,u.original)) {code=644+i;break;}
        if(unsigned c=u.mount_one(i,vendor_dev)) {code=650+10*i+c;break;}
    }
    if (!code) {
        for (unsigned i=0;i<3;++i) if(!list[i].verified(i)) {code=680+i;break;}
        if (!code) progress.checks|=2;
    }
    if(code && errno>0 && errno<1000) progress.detail=errno;
    for(unsigned i=3;i--;) list[i].release(i,vendor_dev);
    if(!code && (progress.cleanup || progress.parts!=3 || progress.mounted!=3 ||
                 progress.unmounted!=3 || progress.released!=3)) return 684;
    return code;
}
} // namespace selection
