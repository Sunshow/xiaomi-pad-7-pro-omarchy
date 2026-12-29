// SPDX-License-Identifier: MIT
// For a diskless QEMU guest ONLY. Requires the virtual-device preflight from
// the mapping tests. The only storage here is one newly created tmpfs file.
#include "virt.inc"

[[noreturn]] static void stop(int line,int err) {
    dprintf(1,"DONE line=%d error=%d\n",line,err);
    reboot(RB_AUTOBOOT);
    _exit(1);
}
#define MUST(x) do { errno=0; if (!(x)) stop(__LINE__,errno); } while(0)
static constexpr int unit=4096;
static constexpr int size=16*1024*1024;
static constexpr int base[]={0,2*1024*1024,6*1024*1024,10*1024*1024};
static constexpr const char *paths[]={"/dev/test","/dev/private","/dev/other","/dev/data"};
static int handle[4];

static int node(int i,dev_t dev) {
    MUST(!mknod(paths[i],S_IFBLK|0600,dev));
    int f=open(paths[i],O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    struct stat st{};
    MUST(f>=0 && !fstat(f,&st) && S_ISBLK(st.st_mode) && st.st_rdev==dev);
    return f;
}

static int make_fixture() {
    MUST(!mount("tmpfs","/ram","tmpfs",MS_NOSUID|MS_NOEXEC|MS_NODEV,"size=24M,mode=0700"));
    struct statfs fs;
    MUST(!statfs("/ram",&fs) && fs.f_type==TMPFS_MAGIC);
    int f=open("/ram/test",O_CREAT|O_EXCL|O_RDWR|O_NOFOLLOW,0600);
    MUST(f>=0 && !unlink("/ram/test") && !ftruncate(f,size));
    // Three synthetic 2 MiB partitions. Never use a partition image or a
    // device path from outside this PID 1, even for the positive control.
    unsigned char header[unit]={};
    for(int i=1;i<=3;i++) {
        unsigned char *entry=header+446+16*(i-1);
        entry[4]=0x83;
        uint32_t start=base[i]/unit, count=(2*1024*1024)/unit;
        memcpy(entry+8,&start,4);
        memcpy(entry+12,&count,4);
    }
    header[510]=0x55;
    header[511]=0xaa;
    MUST(pwrite(f,header,unit,0)==unit);
    handle[0]=node(0,makedev(7,0));
    loop_config cfg{};
    cfg.fd=f;
    cfg.block_size=unit;
    cfg.info.lo_flags=LO_FLAGS_PARTSCAN;
    MUST(!ioctl(handle[0],LOOP_CONFIGURE,&cfg));
    for(int i=1;i<=3;i++) {
        char path[128],buf[64],wanted[64];
        snprintf(path,sizeof(path),"/sys/block/loop0/loop0p%d/start",i);
        int n=snprintf(wanted,sizeof(wanted),"%d\n",base[i]/512);
        MUST(same(path,wanted,n));
        snprintf(path,sizeof(path),"/sys/block/loop0/loop0p%d/size",i);
        MUST(same(path,"4096\n",5));
        snprintf(path,sizeof(path),"/sys/block/loop0/loop0p%d/dev",i);
        int fd=open(path,O_RDONLY|O_NOFOLLOW);
        unsigned ma,mi;
        MUST(fd>=0);
        auto got=read(fd,buf,sizeof(buf)-1);
        MUST(got>0 && !close(fd));
        buf[got]=0;
        dprintf(1,"FIXTURE part=%d dev=%s",i,buf);
        MUST(sscanf(buf,"%u:%u",&ma,&mi)==2 && ma==259 && mi==unsigned(i-1));
        // The block dev_t must be the exact child of our new loop, not a
        // major/minor supplied by the test runner.
        handle[i]=node(i,makedev(ma,mi));
        unsigned long long bytes=0;
        MUST(!ioctl(handle[i],BLKGETSIZE64,&bytes) && bytes==2097152);
    }
    return f;
}

static void protect(int i) {
    int ro=1;
    MUST(!ioctl(handle[i],BLKROSET,&ro));
    ro=0;
    MUST(!ioctl(handle[i],BLKROGET,&ro) && ro==1);
}
static int attempt(int fd,int offset,int tag) {
    unsigned char data[unit];
    memset(data,tag,unit);
    errno=0;
    auto n=pwrite(fd,data,sizeof(data),offset);
    if (n<0) return -errno;
    MUST(n==unit && !fsync(fd));
    return 1;
}
static void exercise(int i,int fd) {
    int ro=-1;
    MUST(!ioctl(handle[i],BLKROGET,&ro));
    unsigned char page[unit];
    int query=open(paths[i],O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    int readback=query<0?-errno:0;
    if (query>=0) {
        MUST(pread(query,page,unit,unit)==unit && !close(query));
        readback=1;
    }
    int writer=open(paths[i],O_RDWR|O_DSYNC|O_CLOEXEC|O_NOFOLLOW);
    int changed=writer<0?-errno:attempt(writer,unit,32+i);
    if (writer>=0) MUST(!close(writer));
    int retained=attempt(handle[i],2*unit,64+i);
    int from_parent=attempt(handle[0],base[i]+3*unit,96+i);
    int values[3]={changed,retained,from_parent};
    for (int k=0;k<3;k++) {
        MUST(pread(fd,page,unit,base[i]+(k+1)*unit)==unit);
        for (auto c:page) MUST(c==(values[k]==1?32*(k+1)+i:0));
    }
    dprintf(1,"BLOCK index=%d ro=%d query=%d commit=%d retained=%d whole=%d\n",
            i,ro,readback,changed,retained,from_parent);
}
#include <initializer_list>
#include "devices.inc"
int main() {
    if (!virt()) return 1;
    int fd=make_fixture();
    if (same("/kind","rules",5)) restricted(fd);
    bool a=same("/kind","parent",6), b=same("/kind","children",8), c=same("/kind","both",4);
    MUST(a||b||c||same("/kind","control",7));
    if (b || c) {protect(1);protect(2);}
    if (a || c) protect(0);
    for(int i=0;i<4;i++) exercise(i,fd);
    for(int i=3;i>=1;i--) MUST(!close(handle[i]));
    MUST(!ioctl(handle[0],LOOP_CLR_FD,0) && !close(handle[0]) && !close(fd));
    MUST(!umount("/ram") && same("/sys/class/block/loop0/size","0\n",2));
    stop(0,0);
}
