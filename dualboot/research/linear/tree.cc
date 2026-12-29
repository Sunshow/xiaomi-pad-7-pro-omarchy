// SPDX-License-Identifier: MIT
// Included only in a derived copy of the diskless QEMU PID 1.
#include "targets.h"
static_assert(sizeof(targets)/sizeof(*targets)==8);
static_assert(sizeof(plan)/sizeof(*plan)==8);

static dev_t directory_device(const char *path) {
    struct stat s;
    CHECK(!lstat(path,&s) && S_ISDIR(s.st_mode));
    return s.st_dev;
}

static dev_t expected_device(unsigned i) {
    char path[64];
    snprintf(path,sizeof(path),"/dev/%s",plan[targets[i].part].name);
    struct stat s;
    CHECK(!lstat(path,&s) && S_ISBLK(s.st_mode));
    return s.st_rdev;
}

static void move_mountpoint(unsigned i,const char *dest,bool undo) {
    char src[64];
    snprintf(src,sizeof(src),"/mnt/%s",plan[targets[i].part].name);
    CHECK(!mount(undo?dest:src,undo?src:dest,nullptr,MS_MOVE,nullptr));
}

// Check the tree against the original fstab order, independently of where
// the test placed the mounts. Move everything back even on a wrong target.
static bool check_tree() {
    const bool swap=same("/case","swap",4),alias=same("/case","alias",5);
    const bool missing=same("/case","missing",7);
    CHECK(swap || alias || missing || same("/case","normal",6));
    const auto system=expected_device(0);
    const char *paths[8];
    for (unsigned i=0;i<8;i++) paths[i]=targets[i].path;
    if (swap) { paths[1]=targets[2].path; paths[2]=targets[1].path; }
    if (alias) paths[3]="/tree/mi_ext";
    const auto before=directory_device("/tree");
    move_mountpoint(0,paths[0],false);
    CHECK(directory_device("/tree")==system && directory_device("/tree/system")==system);
    CHECK(directory_device("/tree/mnt")==system);
    CHECK(!mount("tmpfs","/tree/mnt","tmpfs",MS_NODEV|MS_NOEXEC|MS_NOSUID,"size=1M,mode=0755"));
    const auto mnt=directory_device("/tree/mnt");
    CHECK(mnt!=system && !mkdir("/tree/mnt/vendor",0755) && !mkdir("/tree/mnt/vendor/mi_ext",0755));
    CHECK(directory_device("/tree/mnt/vendor")==mnt && directory_device("/tree/mnt/vendor/mi_ext")==mnt);
    for(unsigned i=1;i<8;i++) {
        CHECK(directory_device(paths[i])==((i==3 && !alias)?mnt:system));
        move_mountpoint(i,paths[i],false);
    }
    // The fstab also binds the Xiaomi extension to a second location.
    const bool bound=!alias && !missing;
    if(bound) {
        CHECK(directory_device("/tree/mi_ext")==system);
        CHECK(!mount(targets[3].path,"/tree/mi_ext",nullptr,MS_BIND,nullptr));
    }
    unsigned mismatch=0;
    identities=0;
    for(unsigned i=0;i<8;i++) {
        const auto &t=targets[i];
        const auto dev=directory_device(t.path);
        if (dev!=expected_device(i)) {
            mismatch|=1u<<i;
            dprintf(1,"REJECT %s at %s\n",plan[t.part].name,t.path);
            continue;
        }
        struct statfs fs;
        struct statvfs vfs;
        constexpr unsigned flags=ST_RDONLY|ST_NODEV|ST_NOEXEC|ST_NOSUID;
        CHECK(!statfs(t.path,&fs) && fs.f_type==EROFS_SUPER_MAGIC_V1);
        CHECK(!statvfs(t.path,&vfs) && (vfs.f_flag&flags)==flags);
        directory(plan[t.part],t.path);
        dprintf(1,"TARGET %s %s ro\n",plan[t.part].name,t.path);
    }
    CHECK(directory_device("/tree/system")==system);
    if(directory_device("/tree/mi_ext")!=expected_device(3)) {
        mismatch|=1u<<8;
        dprintf(1,"BIND missing\n");
    } else if(!alias) {
        struct stat a,b;
        struct statvfs v;
        constexpr unsigned flags=ST_RDONLY|ST_NODEV|ST_NOEXEC|ST_NOSUID;
        CHECK(!lstat(targets[3].path,&a) && !lstat("/tree/mi_ext",&b) &&
              a.st_dev==b.st_dev && a.st_ino==b.st_ino);
        CHECK(!statvfs("/tree/mi_ext",&v) && (v.f_flag&flags)==flags);
        dprintf(1,"BIND same-root ro\n");
    } else dprintf(1,"BIND only-alias\n");
    if(bound) CHECK(!umount("/tree/mi_ext") && directory_device("/tree/mi_ext")==system);
    for(unsigned i=7;i>0;i--) move_mountpoint(i,paths[i],true);
    CHECK(!umount("/tree/mnt") && directory_device("/tree/mnt")==system);
    move_mountpoint(0,paths[0],true);
    CHECK(directory_device("/tree")==before);
    dprintf(1,"TREE mismatches=%u entries=%u returned=8\n",mismatch,identities);
    CHECK(mismatch==(swap?6u:alias?8u:missing?256u:0u));
    return mismatch==0;
}
