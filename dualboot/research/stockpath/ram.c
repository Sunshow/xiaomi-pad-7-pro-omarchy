// SPDX-License-Identifier: MIT
// Standalone PID 1 for a diskless QEMU virt. Reuse only the private Binder
// directory, sealed control devices and loop helpers of the reader test.
#define main original_read_only_main
#include "guest.c"
#undef main
#include <zlib.h>

static unsigned char after[DISK];

static int scratch(void) {
    int f=memfd_create("lab-disk",MFD_CLOEXEC|MFD_ALLOW_SEALING);
    CHECK(f>=0 && write(f,image,DISK)==DISK);
    int mask=F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_SEAL;
    CHECK(!fcntl(f,F_ADD_SEALS,mask) && fcntl(f,F_GET_SEALS)==mask);
    return f;
}

// The sole mutable block node is loop0 on an anonymous 16 MiB file.
static int memory_loop(int f) {
    CHECK(sysline("/sys/block/loop0/size")==2 && !strcmp((char*)buf,"0\n"));
    CHECK(!mknod(paths[0],S_IFBLK|0660,makedev(7,0)) && !chown(paths[0],0,1000));
    int fd=open(paths[0],O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    struct loop_config cfg={.fd=f,.block_size=PAGE};
    cfg.info.lo_sizelimit=DISK;
    CHECK(fd>=0 && !ioctl(fd,LOOP_CONFIGURE,&cfg));
    struct loop_info64 info={0};
    struct stat st;
    int ro=-1,block=0;
    uint64_t length=0;
    CHECK(!ioctl(fd,LOOP_GET_STATUS64,&info) && !fstat(f,&st));
    CHECK(S_ISREG(st.st_mode) && st.st_size==DISK && info.lo_inode==st.st_ino &&
          info.lo_device==st.st_dev && !info.lo_offset && info.lo_sizelimit==DISK);
    CHECK(!ioctl(fd,BLKROGET,&ro) && ro==0 && !ioctl(fd,BLKSSZGET,&block) &&
          block==PAGE && !ioctl(fd,BLKGETSIZE64,&length) && length==DISK);
    return fd;
}

static uint32_t get32(const unsigned char *p) {
    uint32_t n;
    memcpy(&n,p,4);
    return n;
}

static const char *names[]={
#include "names.inc"
};

// All extra names are sentinels referring to read-only loop nodes.
// No partition payload or actual UFS controller is present.
static void label(const char *name,const char *node,int add) {
    char path[128];
    CHECK(snprintf(path,sizeof path,BY "%s",name)>0);
    if (add) CHECK(!symlink(node,path));
    else CHECK(!unlink(path));
}
static void aliases(int add,int extra) {
    for (int i=0;i<59;i++) {
        if (i==10 || i==38 || i==21) continue;
        char node[64];
        snprintf(node,sizeof node,"/dev/block/sde%d",i+1);
        if (add) CHECK(!link(paths[2],node));
        label(names[i],node,add);
        if (!add) CHECK(!unlink(node));
    }
    if (extra) {
        // Existence alone must never be counted as a successful UFS operation.
        const char *primary="/dev/block/sdb1", *secondary="/dev/block/sdc1";
        if (add) CHECK(!link(paths[2],primary) && !link(paths[3],secondary));
        label("xbl_a",primary,add);
        label("xbl_b",secondary,add);
        if (!add) CHECK(!unlink(primary) && !unlink(secondary));
    }
}
static void stats(unsigned long long *writes,unsigned long long *drops) {
    sysline("/sys/block/loop0/stat");
    CHECK(sscanf((char*)buf,"%*u %*u %*u %*u %*u %*u %llu %*u %*u %*u %*u %*u %*u %llu",
                 writes,drops)==2);
}

static void report(int f, int writable, int wide) {
    CHECK(pread(f,after,DISK,0)==DISK);
    int changed=0,other=0;
    for (int i=0;i<DISK;i++) {
        if (after[i]==image[i]) continue;
        ++changed;
        if (!wide && changed<=32) printf("BYTE %d %02x %02x\n",i,image[i],after[i]);
        if (i<PAGE || (i>=5*PAGE && i<DISK-7*PAGE)) ++other;
    }
    if (wide) {
        for (int i=0;i<96;i++) {
            const unsigned char *src=image+2*PAGE+i*128, *dst=after+2*PAGE+i*128;
            if (!memcmp(src,dst,128)) continue;
            CHECK(i<59 && i!=21 && !memcmp(src+16,dst+16,38) && !memcmp(src+55,dst+55,73));
            for (int j=1;j<16;j++) CHECK(dst[j]==dst[0]);
            printf("ENTRY %d %s type=%d flag=%02x\n",i+1,names[i],dst[0],dst[54]);
        }
    }
    for (int i=0;i<2;i++) {
        unsigned char hdr[92];
        memcpy(hdr,after+(i ? DISK-PAGE : PAGE),sizeof hdr);
        uint32_t sum=get32(hdr+16);
        memset(hdr+16,0,4);
        uint64_t lba;
        memcpy(&lba,hdr+72,8);
        CHECK(lba==(i?4095-6:2));
        unsigned char *tab=after+lba*PAGE;
        printf("TABLE %d hdr=%d crc=%d a=%02x b=%02x\n",i,
               sum==crc32(0,hdr,sizeof hdr),get32(hdr+88)==crc32(0,tab,PAGE*3),
               tab[(wide?10:0)*128+54],tab[(wide?38:1)*128+54]);
    }
    printf("DISK changed=%d outside=%d agree=%d\n",changed,other,
           !memcmp(after+2*PAGE,after+DISK-7*PAGE,3*PAGE));
    CHECK(!other && (writable || !changed));
    // Include all padding and both headers, not just the known entry fields.
    for (int i=0;i<DISK;i++) {
        if (after[i]==image[i]) continue;
        int page=i/PAGE, byte=i%PAGE;
        if (page==1 || page==4095)
            CHECK((byte>=16 && byte<20) || (byte>=88 && byte<92));
        else
            CHECK((page>=2 && page<=4) || (page>=4089 && page<=4091));
    }
}

static void run_case(const struct sample *t) {
    printf("BEGIN %s\n",t->name);
    char path[128];
    snprintf(path,sizeof path,"/samples/%s",t->name);
    int sample=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    CHECK(sample>=0 && read(sample,buf,sizeof buf)==PAGE*9 && !close(sample));
    memset(image,0,DISK);
    memcpy(image,buf,PAGE*5);
    memcpy(image+DISK-PAGE,buf+PAGE*5,PAGE);
    memcpy(image+DISK-PAGE*7,buf+PAGE*6,PAGE*3);
    memset(misc,0,MISC);
    memcpy(misc+32768,"\x02\xb0\x0a\x74\x56",5);
    int wide=!strncmp(t->name,"wide",4),extra=!strcmp(t->name,"wide_alias");
    int writable=strcmp(t->name,"sealed") && strcmp(t->name,"wide_ro");
    int disk=writable?scratch():sealed("lab-disk",image,DISK);
    int ab=sealed("lab-misc",misc,MISC);
    int h[4]={writable?memory_loop(disk):attach(0,disk,0,DISK),
              attach(1,ab,0,MISC),attach(2,disk,2<<20,2<<20),attach(3,disk,6<<20,2<<20)};
    CHECK(!symlink(paths[1],BY "misc") && !symlink(paths[2],BY "boot_a") &&
          !symlink(paths[3],BY "boot_b"));
    CHECK(!link(!strcmp(t->name,"query")?"/samples/observe":"/samples/request","/samples/action"));
    if (wide) aliases(1,extra);
    unsigned long long w0,d0;
    stats(&w0,&d0);
    CHECK(!exercise(t,"/samples/prop_a"));
    if (wide) aliases(0,extra);
    CHECK(!fsync(h[0]));
    for (int i=1;i<4;i++) (void)sectors(i);
    unsigned long long w,d;
    stats(&w,&d);
    CHECK(w>=w0 && d>=d0);
    printf("IO sectors_written=%llu discarded=%llu\n",w-w0,d-d0);
    for (int i=3;i>=0;i--)
        CHECK(!ioctl(h[i],LOOP_CLR_FD,0) && !close(h[i]) && !unlink(paths[i]));
    CHECK(!unlink(PROP) && !unlink(BY "boot_a") && !unlink(BY "boot_b") &&
          !unlink(BY "misc") && !unlink("/samples/action"));
    compare(ab,misc,MISC);
    report(disk,writable,wide);
    CHECK(!close(disk) && !close(ab));
    printf("END %s misc=unchanged\n",t->name);
}

int main(void) {
    if (getpid()!=1 || getuid()!=0) return 1;
    setvbuf(stdout,NULL,_IONBF,0);
    umask(0);
    int flags=MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC;
    CHECK(!mount("sysfs","/sys","sysfs",flags,NULL) && !mount("proc","/proc","proc",flags,NULL));
    sysline("/sys/firmware/devicetree/base/model");
    CHECK(!strcmp((char*)buf,"linux,dummy-virt"));
    sysline("/proc/cmdline");
    CHECK(strstr((char*)buf,"muyu.synthetic_only=1"));
    CHECK(!symlink("/dev/block/bootdevice/by-name","/dev/block/by-name"));
    for (unsigned i=0;i<sizeof cases/sizeof *cases;i++) run_case(&cases[i]);
    puts("TRIAL done");
    return reboot(RB_POWER_OFF);
}
