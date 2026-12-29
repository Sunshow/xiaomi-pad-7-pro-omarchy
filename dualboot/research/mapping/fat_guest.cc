// SPDX-License-Identifier: MIT
// QEMU with no disks. Only open a private synthetic initramfs file as loop0.
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <dirent.h>
#include <linux/loop.h>
#include <linux/fs.h>
#include <linux/magic.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/sysmacros.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <unistd.h>
[[noreturn]] static void report(int line) {
    dprintf(1,"FATCHECK line=%d errno=%d\n",line,line?errno:0);
    reboot(RB_AUTOBOOT);
    _exit(1);
}
#define REQUIRE(x) do { if (!(x)) report(__LINE__); } while (0)
static bool equal(const char *path,const char *want,size_t len) {
    char b[64];
    int fd=open(path,O_RDONLY|O_NOFOLLOW);
    if (fd<0) return false;
    auto n=read(fd,b,sizeof b);
    return !close(fd) && n==ssize_t(len) && !memcmp(b,want,len);
}
int main() {
    constexpr int flags=MS_RDONLY|MS_NOEXEC|MS_NODEV|MS_NOSUID;
    if (getpid()!=1 || mount("sysfs","/sys","sysfs",flags,nullptr) ||
        !equal("/sys/firmware/devicetree/base/compatible","linux,dummy-virt",17) ||
        !equal("/sys/class/block/loop0/dev","7:0\n",4) ||
        !equal("/sys/class/block/loop0/size","0\n",2)) return 1;
    int backing=open("/synthetic",O_RDONLY|O_NOFOLLOW);
    struct stat st{};
    REQUIRE(backing>=0 && !fstat(backing,&st) && S_ISREG(st.st_mode) && st.st_size==4194304);
    REQUIRE(!mknod("/dev/sample",S_IFBLK|0400,makedev(7,0)));
    int fd=open("/dev/sample",O_RDONLY|O_NOFOLLOW);
    loop_config cfg{};
    cfg.fd=backing;
    cfg.block_size=4096;
    cfg.info.lo_flags=LO_FLAGS_READ_ONLY;
    int ro=0;
    REQUIRE(fd>=0 && !ioctl(fd,LOOP_CONFIGURE,&cfg) && !close(backing) &&
            !ioctl(fd,BLKROGET,&ro) && ro==1);
    REQUIRE(!mount("/dev/sample","/mnt","vfat",flags,
             "shortname=lower,uid=1000,gid=1000,dmask=227,fmask=337"));
    struct statfs fs{};
    REQUIRE(!statfs("/mnt",&fs) && fs.f_type==MSDOS_SUPER_MAGIC && (fs.f_flags&flags)==flags);
    int file=open("/mnt/TEST.BIN",O_RDONLY|O_NOFOLLOW);
    REQUIRE(file>=0 && !fstat(file,&st) && st.st_size==102*16384);
    unsigned char b[4096];
    for (int i=0;i<408;++i) {
        REQUIRE(read(file,b,sizeof b)==ssize_t(sizeof b));
        for (auto x:b) REQUIRE(x==unsigned(i/4+2));
    }
    REQUIRE(read(file,b,1)==0 && !close(file));
    dprintf(1,"FATCHECK readonly=1 clusters=102 end=1716224 block_size=%ld blocks=%lu\n",
            long(fs.f_bsize),static_cast<unsigned long>(fs.f_blocks));
    REQUIRE(!umount("/mnt") && !ioctl(fd,LOOP_CLR_FD,0) && !close(fd));
    report(0);
}
